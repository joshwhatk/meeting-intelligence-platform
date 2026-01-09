"""Action item and decision extraction service using GPT-4o-mini."""

import json
import logging
import time
from typing import Dict, List, Optional
from openai import AsyncOpenAI
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class ExtractionError(Exception):
    """Custom exception for extraction errors."""
    pass


class ExtractionService:
    """
    Service for extracting action items and decisions from meeting transcripts.

    Features:
    - Action item detection with owner and due date
    - Decision extraction with confidence scores
    - JSON structured output
    - Source segment tracking
    """

    def __init__(self):
        """Initialize the extraction service with OpenAI client."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )
        self.model = settings.gpt_model
        self.temperature = 0.2  # Lower for more consistent extraction
        self.max_tokens = 1000

        self.stats = {
            "total_extractions": 0,
            "successful_extractions": 0,
            "failed_extractions": 0,
            "total_action_items": 0,
            "total_decisions": 0,
            "total_api_time": 0.0,
        }

        logger.info(
            f"ExtractionService initialized with model: {self.model}, "
            f"temperature: {self.temperature}"
        )

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, ExtractionError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def extract_from_transcript(
        self,
        transcript_text: str,
        meeting_context: Optional[Dict] = None,
    ) -> Dict:
        """
        Extract action items and decisions from transcript text.

        Args:
            transcript_text: Meeting transcript to analyze
            meeting_context: Optional meeting metadata (title, agenda)

        Returns:
            Dictionary with extraction results:
            {
                "action_items": [
                    {
                        "description": "Task description",
                        "owner": "Person name or null",
                        "due_date": "Date string or null",
                        "confidence": 0.9
                    }
                ],
                "decisions": [
                    {
                        "description": "Decision description",
                        "confidence": 0.85
                    }
                ]
            }

        Raises:
            ExtractionError: If extraction fails after retries
        """
        start_time = time.time()
        self.stats["total_extractions"] += 1

        try:
            # Build the prompt
            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(
                transcript_text=transcript_text,
                meeting_context=meeting_context
            )

            logger.info(
                f"Extracting action items and decisions from transcript "
                f"({len(transcript_text)} chars)"
            )

            # Call GPT-4o-mini with JSON mode
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                response_format={"type": "json_object"}
            )

            api_time = time.time() - start_time

            # Parse JSON response
            content = response.choices[0].message.content
            result_json = json.loads(content)

            # Extract and validate action items
            action_items = result_json.get("action_items", [])
            if not isinstance(action_items, list):
                action_items = []

            # Clean and validate action items
            validated_action_items = []
            for item in action_items:
                if isinstance(item, dict) and item.get("description"):
                    validated_item = {
                        "description": str(item["description"]).strip(),
                        "owner": str(item.get("owner", "")).strip() or None,
                        "due_date": str(item.get("due_date", "")).strip() or None,
                        "confidence": float(item.get("confidence", 0.8))
                    }
                    validated_action_items.append(validated_item)

            # Extract and validate decisions
            decisions = result_json.get("decisions", [])
            if not isinstance(decisions, list):
                decisions = []

            # Clean and validate decisions
            validated_decisions = []
            for decision in decisions:
                if isinstance(decision, dict) and decision.get("description"):
                    validated_decision = {
                        "description": str(decision["description"]).strip(),
                        "confidence": float(decision.get("confidence", 0.8))
                    }
                    validated_decisions.append(validated_decision)

            # Build result
            result = {
                "action_items": validated_action_items,
                "decisions": validated_decisions,
                "api_time": api_time,
            }

            # Update statistics
            self.stats["successful_extractions"] += 1
            self.stats["total_action_items"] += len(validated_action_items)
            self.stats["total_decisions"] += len(validated_decisions)
            self.stats["total_api_time"] += api_time

            logger.info(
                f"Extraction successful: {len(validated_action_items)} action items, "
                f"{len(validated_decisions)} decisions, API time: {api_time:.2f}s"
            )

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            self.stats["failed_extractions"] += 1
            raise ExtractionError(f"Invalid JSON response: {e}") from e

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during extraction: {e}")
            self.stats["failed_extractions"] += 1
            raise ExtractionError(f"HTTP error: {e}") from e

        except Exception as e:
            logger.error(f"Unexpected error during extraction: {e}")
            self.stats["failed_extractions"] += 1
            raise ExtractionError(f"Extraction failed: {e}") from e

    def _build_system_prompt(self) -> str:
        """Build the system prompt for extraction."""
        return """You are an expert at analyzing meeting conversations and extracting structured information.

Your task is to identify:
1. **Action Items**: Specific tasks or commitments assigned to people
2. **Decisions**: Conclusions, agreements, or choices made during the meeting

Guidelines for Action Items:
- Must be actionable tasks or commitments
- Extract the person responsible if mentioned (owner)
- Extract due date/deadline if mentioned
- Include a confidence score (0.0-1.0) based on how explicit the action item is
- Examples: "John will prepare the report", "Team agreed Sarah should contact the client by Friday"

Guidelines for Decisions:
- Must be clear decisions, conclusions, or agreements
- Not just discussions or opinions
- Include a confidence score (0.0-1.0) based on how definitive the decision is
- Examples: "Decided to use React for the frontend", "Agreed to move forward with Option B"

Important:
- Only extract clear, explicit action items and decisions
- Don't infer or assume - be conservative
- If no action items or decisions are found, return empty arrays
- Confidence should be high (>0.8) for explicit statements, lower (0.5-0.7) for implicit ones

Return your response as JSON with this exact structure:
{
  "action_items": [
    {
      "description": "Clear description of the action item",
      "owner": "Name of person responsible or null",
      "due_date": "Deadline if mentioned or null",
      "confidence": 0.9
    }
  ],
  "decisions": [
    {
      "description": "Clear description of the decision",
      "confidence": 0.85
    }
  ]
}"""

    def _build_user_prompt(
        self,
        transcript_text: str,
        meeting_context: Optional[Dict] = None
    ) -> str:
        """Build the user prompt with transcript and context."""
        parts = []

        # Add meeting context if available
        if meeting_context:
            context_parts = []
            if meeting_context.get("title"):
                context_parts.append(f"Meeting: {meeting_context['title']}")
            if meeting_context.get("agenda"):
                context_parts.append(f"Agenda: {meeting_context['agenda']}")

            if context_parts:
                parts.append("MEETING CONTEXT:")
                parts.extend(context_parts)
                parts.append("")

        # Add transcript
        parts.append("MEETING TRANSCRIPT:")
        parts.append(transcript_text)
        parts.append("")

        # Add instruction
        parts.append(
            "Analyze this conversation and extract all action items and decisions. "
            "Be thorough but only include clear, explicit items."
        )

        return "\n".join(parts)

    async def extract_from_meeting(
        self,
        meeting_id: str,
        transcript_segments: List[Dict],
        meeting_context: Optional[Dict] = None,
    ) -> Dict:
        """
        Extract action items and decisions from meeting transcript segments.

        Args:
            meeting_id: Meeting UUID
            transcript_segments: List of transcript segment dicts
            meeting_context: Meeting metadata

        Returns:
            Dictionary with extraction results plus segment tracking
        """
        # Combine transcript segments into one text
        transcript_text = "\n\n".join([
            f"[Chunk {seg.get('chunk_index', '?')}] {seg.get('text', '')}"
            for seg in transcript_segments
            if seg.get('text')
        ])

        if not transcript_text.strip():
            raise ExtractionError("No transcript text to analyze")

        logger.info(
            f"Extracting from meeting {meeting_id}: "
            f"{len(transcript_segments)} segments, "
            f"{len(transcript_text)} chars"
        )

        # Extract action items and decisions
        result = await self.extract_from_transcript(
            transcript_text=transcript_text,
            meeting_context=meeting_context
        )

        # Add meeting_id and segment IDs to result
        result["meeting_id"] = meeting_id
        result["source_segment_ids"] = [seg.get("id") for seg in transcript_segments if seg.get("id")]

        return result

    def get_statistics(self) -> Dict:
        """
        Get extraction service statistics.

        Returns:
            Dictionary with statistics
        """
        avg_api_time = (
            self.stats["total_api_time"] / self.stats["successful_extractions"]
            if self.stats["successful_extractions"] > 0
            else 0.0
        )

        avg_action_items = (
            self.stats["total_action_items"] / self.stats["successful_extractions"]
            if self.stats["successful_extractions"] > 0
            else 0.0
        )

        avg_decisions = (
            self.stats["total_decisions"] / self.stats["successful_extractions"]
            if self.stats["successful_extractions"] > 0
            else 0.0
        )

        return {
            **self.stats,
            "average_api_time": round(avg_api_time, 2),
            "average_action_items_per_meeting": round(avg_action_items, 1),
            "average_decisions_per_meeting": round(avg_decisions, 1),
            "success_rate": (
                round(
                    self.stats["successful_extractions"]
                    / self.stats["total_extractions"]
                    * 100,
                    1,
                )
                if self.stats["total_extractions"] > 0
                else 0.0
            ),
        }


# Global extraction service instance
extraction_service = ExtractionService()

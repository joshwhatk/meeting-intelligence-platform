"""GPT-4o-mini summarization service for incremental meeting summaries."""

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


class SummarizationError(Exception):
    """Custom exception for summarization errors."""
    pass


class SummarizationService:
    """
    Service for generating incremental meeting summaries using GPT-4o-mini.

    Features:
    - Incremental updates: maintains context from previous summary
    - Concise bullet points: 3-5 key points
    - JSON structured output
    - Version tracking
    """

    def __init__(self):
        """Initialize the summarization service with OpenAI client."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )
        self.model = settings.gpt_model
        self.temperature = 0.3  # More deterministic
        self.max_tokens = 500

        self.stats = {
            "total_summaries": 0,
            "successful_summaries": 0,
            "failed_summaries": 0,
            "total_api_time": 0.0,
        }

        logger.info(
            f"SummarizationService initialized with model: {self.model}, "
            f"temperature: {self.temperature}"
        )

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, SummarizationError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def generate_summary(
        self,
        new_transcript: str,
        current_summary: Optional[List[str]] = None,
        meeting_context: Optional[Dict] = None,
    ) -> Dict:
        """
        Generate or update a meeting summary with new transcript content.

        Args:
            new_transcript: New transcript text to incorporate
            current_summary: Current summary bullets (if any)
            meeting_context: Optional meeting metadata (title, agenda)

        Returns:
            Dictionary with summary results:
            {
                "bullets": ["Point 1", "Point 2", ...],
                "version": 2,
                "model": "gpt-4o-mini",
                "timestamp": 1234567890.0
            }

        Raises:
            SummarizationError: If summarization fails after retries
        """
        start_time = time.time()
        self.stats["total_summaries"] += 1

        try:
            # Build the prompt
            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(
                new_transcript=new_transcript,
                current_summary=current_summary,
                meeting_context=meeting_context
            )

            logger.info(
                f"Generating summary: current_bullets={len(current_summary or [])}, "
                f"new_transcript_length={len(new_transcript)}"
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

            # Extract bullets
            bullets = result_json.get("bullets", [])

            # Validate bullets
            if not bullets or not isinstance(bullets, list):
                raise SummarizationError(
                    f"Invalid response format: expected list of bullets, got {type(bullets)}"
                )

            # Clean and validate bullets
            bullets = [str(bullet).strip() for bullet in bullets if bullet]

            if len(bullets) < 1:
                raise SummarizationError("Summary must contain at least 1 bullet point")

            # Build result
            result = {
                "bullets": bullets,
                "version": (len(current_summary) if current_summary else 0) + 1,
                "model": self.model,
                "timestamp": time.time(),
                "api_time": api_time,
            }

            # Update statistics
            self.stats["successful_summaries"] += 1
            self.stats["total_api_time"] += api_time

            logger.info(
                f"Summary generated successfully: {len(bullets)} bullets, "
                f"API time: {api_time:.2f}s"
            )
            logger.debug(f"Summary bullets: {bullets}")

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            self.stats["failed_summaries"] += 1
            raise SummarizationError(f"Invalid JSON response: {e}") from e

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during summarization: {e}")
            self.stats["failed_summaries"] += 1
            raise SummarizationError(f"HTTP error: {e}") from e

        except Exception as e:
            logger.error(f"Unexpected error during summarization: {e}")
            self.stats["failed_summaries"] += 1
            raise SummarizationError(f"Summarization failed: {e}") from e

    def _build_system_prompt(self) -> str:
        """Build the system prompt for the summarization model."""
        return """You are a professional meeting assistant that creates concise, accurate summaries.

Your task is to maintain a running summary of meeting discussions. When given new conversation content, you should:
1. Review the current summary (if provided)
2. Incorporate new information from the conversation
3. Maintain key points while staying concise
4. Return 3-5 bullet points that capture the essential discussion

Guidelines:
- Each bullet should be a complete, informative sentence
- Focus on decisions, key topics, and important information
- Avoid redundancy - consolidate similar points
- Be specific and factual
- Use professional language

Return your response as JSON with this structure:
{
  "bullets": [
    "First key point from the meeting...",
    "Second key point...",
    "Third key point..."
  ]
}"""

    def _build_user_prompt(
        self,
        new_transcript: str,
        current_summary: Optional[List[str]] = None,
        meeting_context: Optional[Dict] = None
    ) -> str:
        """Build the user prompt with context and new transcript."""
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

        # Add current summary if exists
        if current_summary:
            parts.append("CURRENT SUMMARY:")
            for i, bullet in enumerate(current_summary, 1):
                parts.append(f"{i}. {bullet}")
            parts.append("")

        # Add new transcript
        parts.append("NEW CONVERSATION:")
        parts.append(new_transcript)
        parts.append("")

        # Add instruction
        if current_summary:
            parts.append(
                "Update the summary to incorporate the new conversation. "
                "Consolidate related points and maintain 3-5 key bullets."
            )
        else:
            parts.append(
                "Create a summary of the conversation with 3-5 key bullet points."
            )

        return "\n".join(parts)

    async def summarize_meeting(
        self,
        meeting_id: str,
        transcript_segments: List[Dict],
        current_summary: Optional[List[str]] = None,
        meeting_context: Optional[Dict] = None,
    ) -> Dict:
        """
        Summarize a meeting based on transcript segments.

        Args:
            meeting_id: Meeting UUID
            transcript_segments: List of transcript segment dicts
            current_summary: Current summary bullets (if any)
            meeting_context: Meeting metadata

        Returns:
            Dictionary with summary results
        """
        # Combine transcript segments into one text
        transcript_text = "\n\n".join([
            f"[Chunk {seg.get('chunk_index', '?')}] {seg.get('text', '')}"
            for seg in transcript_segments
            if seg.get('text')
        ])

        if not transcript_text.strip():
            raise SummarizationError("No transcript text to summarize")

        logger.info(
            f"Summarizing meeting {meeting_id}: "
            f"{len(transcript_segments)} segments, "
            f"{len(transcript_text)} chars"
        )

        # Generate summary
        result = await self.generate_summary(
            new_transcript=transcript_text,
            current_summary=current_summary,
            meeting_context=meeting_context
        )

        # Add meeting_id to result
        result["meeting_id"] = meeting_id

        return result

    def get_statistics(self) -> Dict:
        """
        Get summarization service statistics.

        Returns:
            Dictionary with statistics
        """
        avg_api_time = (
            self.stats["total_api_time"] / self.stats["successful_summaries"]
            if self.stats["successful_summaries"] > 0
            else 0.0
        )

        return {
            **self.stats,
            "average_api_time": round(avg_api_time, 2),
            "success_rate": (
                round(
                    self.stats["successful_summaries"]
                    / self.stats["total_summaries"]
                    * 100,
                    1,
                )
                if self.stats["total_summaries"] > 0
                else 0.0
            ),
        }


# Global summarization service instance
summarization_service = SummarizationService()

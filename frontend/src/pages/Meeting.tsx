import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { meetingApi } from '@/lib/api';
import type { MeetingDetail, Summary, ActionItem, Decision } from '@/lib/types';
import { ArrowLeft, Calendar, Clock, Users } from 'lucide-react';

export default function Meeting() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [meeting, setMeeting] = useState<MeetingDetail | null>(null);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [actions, setActions] = useState<ActionItem[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (id) {
      loadMeetingData(id);
    }
  }, [id]);

  async function loadMeetingData(meetingId: string) {
    try {
      setLoading(true);
      const [meetingData, summaryData, actionsData, decisionsData] = await Promise.all([
        meetingApi.get(meetingId),
        meetingApi.getSummary(meetingId),
        meetingApi.getActions(meetingId),
        meetingApi.getDecisions(meetingId),
      ]);

      setMeeting(meetingData);
      setSummaries(summaryData);
      setActions(actionsData);
      setDecisions(decisionsData);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load meeting');
    } finally {
      setLoading(false);
    }
  }

  function formatDate(timestamp: number): string {
    return new Date(timestamp * 1000).toLocaleString();
  }

  function formatDuration(start: number, end?: number): string {
    const duration = (end || Date.now() / 1000) - start;
    const minutes = Math.floor(duration / 60);
    const hours = Math.floor(minutes / 60);

    if (hours > 0) {
      return `${hours}h ${minutes % 60}m`;
    }
    return `${minutes}m`;
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
          <p className="mt-4 text-gray-600">Loading meeting...</p>
        </div>
      </div>
    );
  }

  if (error || !meeting) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <h2 className="text-2xl font-bold text-gray-900 mb-2">
            Meeting Not Found
          </h2>
          <p className="text-gray-600 mb-6">{error || 'This meeting does not exist'}</p>
          <button onClick={() => navigate('/')} className="btn-primary">
            Back to Home
          </button>
        </div>
      </div>
    );
  }

  const latestSummary = summaries[summaries.length - 1];

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <button
            onClick={() => navigate('/')}
            className="flex items-center gap-2 text-gray-600 hover:text-gray-900 mb-4"
          >
            <ArrowLeft className="w-5 h-5" />
            Back to Meetings
          </button>

          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-3xl font-bold text-gray-900">{meeting.title}</h1>
              <p className="mt-2 text-gray-600">{meeting.agenda}</p>

              <div className="mt-4 flex items-center gap-6 text-sm text-gray-500">
                <div className="flex items-center gap-2">
                  <Calendar className="w-4 h-4" />
                  {formatDate(meeting.started_at)}
                </div>
                <div className="flex items-center gap-2">
                  <Clock className="w-4 h-4" />
                  {formatDuration(meeting.started_at, meeting.ended_at)}
                </div>
                <span
                  className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${
                    meeting.status === 'in_progress'
                      ? 'bg-green-100 text-green-800'
                      : 'bg-gray-100 text-gray-800'
                  }`}
                >
                  {meeting.status === 'in_progress' ? 'In Progress' : 'Completed'}
                </span>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Column - Transcript */}
          <div className="lg:col-span-2 space-y-6">
            <div className="card">
              <h2 className="text-xl font-bold text-gray-900 mb-4">Transcript</h2>
              {meeting.transcript_segments.length === 0 ? (
                <p className="text-gray-500 text-center py-8">
                  No transcripts yet. Start recording to see live transcription.
                </p>
              ) : (
                <div className="space-y-4">
                  {meeting.transcript_segments.map((segment) => (
                    <div key={segment.id} className="pb-4 border-b border-gray-200 last:border-0">
                      <div className="flex items-center gap-2 text-xs text-gray-500 mb-1">
                        <span>Chunk {segment.chunk_index + 1}</span>
                        <span>•</span>
                        <span>{new Date(segment.created_at * 1000).toLocaleTimeString()}</span>
                      </div>
                      <p className="text-gray-900">{segment.text}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Right Column - Summary, Actions, Decisions */}
          <div className="space-y-6">
            {/* Summary */}
            <div className="card">
              <h2 className="text-lg font-bold text-gray-900 mb-3">Summary</h2>
              {latestSummary ? (
                <div>
                  <div className="text-xs text-gray-500 mb-3">
                    Version {latestSummary.version}
                  </div>
                  <ul className="space-y-2">
                    {latestSummary.bullets.map((bullet, idx) => (
                      <li key={idx} className="flex gap-2">
                        <span className="text-primary-600 font-bold">•</span>
                        <span className="text-gray-700 text-sm">{bullet}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="text-gray-500 text-sm">
                  Summary will appear as the meeting progresses.
                </p>
              )}
            </div>

            {/* Action Items */}
            <div className="card">
              <h2 className="text-lg font-bold text-gray-900 mb-3">Action Items</h2>
              {actions.length === 0 ? (
                <p className="text-gray-500 text-sm">
                  No action items extracted yet.
                </p>
              ) : (
                <ul className="space-y-3">
                  {actions.map((action) => (
                    <li key={action.id} className="pb-3 border-b border-gray-200 last:border-0">
                      <p className="text-sm text-gray-900">{action.description}</p>
                      {action.owner && (
                        <div className="mt-1 flex items-center gap-2 text-xs text-gray-500">
                          <Users className="w-3 h-3" />
                          <span>{action.owner}</span>
                          {action.due_date && (
                            <>
                              <span>•</span>
                              <span>Due: {action.due_date}</span>
                            </>
                          )}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {/* Decisions */}
            <div className="card">
              <h2 className="text-lg font-bold text-gray-900 mb-3">Decisions</h2>
              {decisions.length === 0 ? (
                <p className="text-gray-500 text-sm">
                  No decisions extracted yet.
                </p>
              ) : (
                <ul className="space-y-3">
                  {decisions.map((decision) => (
                    <li key={decision.id} className="pb-3 border-b border-gray-200 last:border-0">
                      <p className="text-sm text-gray-900">{decision.description}</p>
                      <div className="mt-1 text-xs text-gray-500">
                        Confidence: {(decision.confidence * 100).toFixed(0)}%
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

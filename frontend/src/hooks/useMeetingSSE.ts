import { useEffect, useRef, useState } from 'react';
import { createSSEConnection } from '@/lib/api';
import type {
  TranscriptEvent,
  SummaryEvent,
  ActionItemEvent,
  DecisionEvent,
} from '@/lib/types';

export interface UseMeetingSSEOptions {
  meetingId: string;
  onTranscript?: (data: TranscriptEvent) => void;
  onSummary?: (data: SummaryEvent) => void;
  onActionItem?: (data: ActionItemEvent) => void;
  onDecision?: (data: DecisionEvent) => void;
  autoConnect?: boolean;
}

export interface UseMeetingSSEResult {
  isConnected: boolean;
  error: string | null;
  connect: () => void;
  disconnect: () => void;
}

/**
 * Hook for receiving real-time updates via Server-Sent Events
 */
export function useMeetingSSE(options: UseMeetingSSEOptions): UseMeetingSSEResult {
  const {
    meetingId,
    onTranscript,
    onSummary,
    onActionItem,
    onDecision,
    autoConnect = true,
  } = options;

  const [isConnected, setIsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);

  const connect = () => {
    if (eventSourceRef.current) {
      console.log('SSE already connected');
      return;
    }

    try {
      console.log('Connecting to SSE for meeting:', meetingId);

      const eventSource = createSSEConnection(meetingId, {
        onConnected: (data) => {
          console.log('SSE connected:', data);
          setIsConnected(true);
          setError(null);
        },
        onTranscript: (data) => {
          console.log('SSE transcript:', data);
          if (onTranscript) {
            onTranscript(data);
          }
        },
        onSummary: (data) => {
          console.log('SSE summary:', data);
          if (onSummary) {
            onSummary(data);
          }
        },
        onActionItem: (data) => {
          console.log('SSE action item:', data);
          if (onActionItem) {
            onActionItem(data);
          }
        },
        onDecision: (data) => {
          console.log('SSE decision:', data);
          if (onDecision) {
            onDecision(data);
          }
        },
        onError: (event) => {
          console.error('SSE error:', event);
          setError('Connection error');
          setIsConnected(false);
        },
      });

      eventSourceRef.current = eventSource;

      // Handle connection close
      eventSource.addEventListener('error', () => {
        if (eventSource.readyState === EventSource.CLOSED) {
          console.log('SSE connection closed');
          setIsConnected(false);
          eventSourceRef.current = null;
        }
      });
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to connect to SSE';
      console.error('SSE connection error:', errorMessage);
      setError(errorMessage);
    }
  };

  const disconnect = () => {
    if (eventSourceRef.current) {
      console.log('Disconnecting SSE...');
      eventSourceRef.current.close();
      eventSourceRef.current = null;
      setIsConnected(false);
    }
  };

  // Auto-connect on mount
  useEffect(() => {
    if (autoConnect) {
      connect();
    }

    // Cleanup on unmount
    return () => {
      disconnect();
    };
  }, [meetingId, autoConnect]);

  return {
    isConnected,
    error,
    connect,
    disconnect,
  };
}

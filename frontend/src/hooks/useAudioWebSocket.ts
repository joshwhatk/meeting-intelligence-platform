import { useState, useRef, useCallback, useEffect } from 'react';
import { getAudioWebSocketUrl } from '@/lib/api';

export interface AudioWebSocketState {
  isConnected: boolean;
  error: string | null;
  messagesSent: number;
  bytesSent: number;
}

export interface AudioWebSocketControls {
  connect: () => Promise<void>;
  disconnect: () => void;
  sendAudio: (audioBlob: Blob) => Promise<void>;
  isConnected: () => boolean;
}

export interface UseAudioWebSocketOptions {
  meetingId: string;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Error) => void;
  onMessage?: (data: any) => void;
  autoConnect?: boolean;
}

export interface UseAudioWebSocketResult {
  state: AudioWebSocketState;
  controls: AudioWebSocketControls;
}

/**
 * Hook for managing WebSocket connection for audio streaming
 */
export function useAudioWebSocket(
  options: UseAudioWebSocketOptions
): UseAudioWebSocketResult {
  const {
    meetingId,
    onConnect,
    onDisconnect,
    onError,
    onMessage,
    autoConnect = false,
  } = options;

  const [state, setState] = useState<AudioWebSocketState>({
    isConnected: false,
    error: null,
    messagesSent: 0,
    bytesSent: 0,
  });

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const isConnectedRef = useRef<boolean>(false);

  /**
   * Connect to WebSocket
   */
  const connect = useCallback((): Promise<void> => {
    return new Promise((resolve, reject) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        console.log('WebSocket already connected');
        resolve();
        return;
      }

      try {
        const wsUrl = getAudioWebSocketUrl(meetingId);
        console.log('Connecting to WebSocket:', wsUrl);

        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;

        // Set binary type for audio data
        ws.binaryType = 'arraybuffer';

        // Connection timeout
        const connectionTimeout = setTimeout(() => {
          if (ws.readyState !== WebSocket.OPEN) {
            ws.close();
            reject(new Error('WebSocket connection timeout'));
          }
        }, 10000); // 10 second timeout

        ws.onopen = () => {
          clearTimeout(connectionTimeout);
          console.log('WebSocket connected');
          isConnectedRef.current = true;
          setState((prev) => ({
            ...prev,
            isConnected: true,
            error: null,
          }));

          if (onConnect) {
            onConnect();
          }

          resolve();
        };

        ws.onmessage = (event) => {
          // Handle messages from server (acknowledgments, errors, etc.)
          try {
            const data = JSON.parse(event.data);
            console.log('WebSocket message:', data);

            if (onMessage) {
              onMessage(data);
            }
          } catch (error) {
            console.error('Failed to parse WebSocket message:', error);
          }
        };

        ws.onerror = (event) => {
          clearTimeout(connectionTimeout);
          console.error('WebSocket error:', event);
          const error = new Error('WebSocket connection error');
          setState((prev) => ({
            ...prev,
            error: error.message,
          }));

          if (onError) {
            onError(error);
          }

          reject(error);
        };

        ws.onclose = (event) => {
          clearTimeout(connectionTimeout);
          console.log('WebSocket closed:', event.code, event.reason);
          isConnectedRef.current = false;
          setState((prev) => ({
            ...prev,
            isConnected: false,
          }));

          wsRef.current = null;

          if (onDisconnect) {
            onDisconnect();
          }

          // Don't auto-reconnect on normal closure
          if (event.code !== 1000 && event.code !== 1001) {
            console.log('WebSocket closed abnormally, attempting reconnect in 3s...');
            reconnectTimeoutRef.current = window.setTimeout(() => {
              connect();
            }, 3000);
          }
        };
      } catch (error) {
        const err = error instanceof Error ? error : new Error('Failed to connect WebSocket');
        console.error('WebSocket connection error:', err);
        setState((prev) => ({
          ...prev,
          error: err.message,
        }));

        if (onError) {
          onError(err);
        }

        reject(err);
      }
    });
  }, [meetingId, onConnect, onDisconnect, onError, onMessage]);

  /**
   * Disconnect from WebSocket
   */
  const disconnect = useCallback(() => {
    // Clear any pending reconnect
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    if (wsRef.current) {
      console.log('Disconnecting WebSocket...');
      wsRef.current.close(1000, 'Client disconnect');
      wsRef.current = null;
    }

    isConnectedRef.current = false;
    setState((prev) => ({
      ...prev,
      isConnected: false,
    }));
  }, []);

  /**
   * Send audio data through WebSocket
   */
  const sendAudio = useCallback(async (audioBlob: Blob): Promise<void> => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      throw new Error('WebSocket not connected');
    }

    try {
      // Convert Blob to ArrayBuffer
      const arrayBuffer = await audioBlob.arrayBuffer();

      // Send binary data
      wsRef.current.send(arrayBuffer);

      // Update statistics
      setState((prev) => ({
        ...prev,
        messagesSent: prev.messagesSent + 1,
        bytesSent: prev.bytesSent + arrayBuffer.byteLength,
      }));
    } catch (error) {
      const err = error instanceof Error ? error : new Error('Failed to send audio');
      console.error('Failed to send audio:', err);

      if (onError) {
        onError(err);
      }

      throw err;
    }
  }, [onError]);

  // Auto-connect on mount if enabled
  useEffect(() => {
    if (autoConnect) {
      connect().catch((error) => {
        console.error('Auto-connect failed:', error);
      });
    }

    // Cleanup on unmount
    return () => {
      disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoConnect]);

  /**
   * Check if WebSocket is connected (using ref for immediate value)
   */
  const isConnected = useCallback(() => {
    return isConnectedRef.current && wsRef.current?.readyState === WebSocket.OPEN;
  }, []);

  return {
    state,
    controls: {
      connect,
      disconnect,
      sendAudio,
      isConnected,
    },
  };
}

import { useEffect, useState } from 'react';
import { Mic, MicOff, Square, Pause, Play, Loader2 } from 'lucide-react';
import { useAudioRecorder } from '@/hooks/useAudioRecorder';
import { useAudioWebSocket } from '@/hooks/useAudioWebSocket';
import AudioVisualizer from './AudioVisualizer';

export interface RecordingControlsProps {
  meetingId: string;
  onRecordingStart?: () => void;
  onRecordingStop?: () => void;
  onError?: (error: Error) => void;
}

/**
 * Recording controls component with audio streaming
 */
export default function RecordingControls({
  meetingId,
  onRecordingStart,
  onRecordingStop,
  onError,
}: RecordingControlsProps) {
  const [wsConnecting, setWsConnecting] = useState(false);
  const [wsMessage, setWsMessage] = useState<string>('');

  // WebSocket for audio streaming
  const { state: wsState, controls: wsControls } = useAudioWebSocket({
    meetingId,
    onConnect: () => {
      console.log('WebSocket connected');
      setWsConnecting(false);
      setWsMessage('Connected to server');
    },
    onDisconnect: () => {
      console.log('WebSocket disconnected');
      setWsMessage('');
    },
    onError: (error) => {
      console.error('WebSocket error:', error);
      setWsConnecting(false);
      if (onError) {
        onError(error);
      }
    },
    onMessage: (data) => {
      console.log('WebSocket message:', data);
      if (data.type === 'connection_established') {
        setWsMessage(data.message || 'Ready to record');
      }
    },
  });

  // Audio recorder
  const { state: recorderState, controls: recorderControls, mediaStream } = useAudioRecorder({
    onAudioData: async (audioBlob) => {
      // Stream audio data to backend via WebSocket
      const connected = wsControls.isConnected();
      console.log(`Audio data available: ${audioBlob.size} bytes, WS connected: ${connected}`);
      if (connected) {
        try {
          await wsControls.sendAudio(audioBlob);
          console.log(`Sent ${audioBlob.size} bytes`);
        } catch (error) {
          console.error('Failed to send audio:', error);
        }
      } else {
        console.warn('WebSocket not connected, audio chunk not sent');
      }
    },
    onError: (error) => {
      console.error('Recording error:', error);
      if (onError) {
        onError(error);
      }
    },
    onRecordingComplete: () => {
      console.log('Recording complete');
      wsControls.disconnect();
      if (onRecordingStop) {
        onRecordingStop();
      }
    },
    mimeType: 'audio/ogg; codecs=opus', // Ogg/Opus format - better for streaming
    timeslice: 1000, // Send audio chunks every 1 second
  });

  /**
   * Start recording
   */
  async function handleStartRecording() {
    try {
      // Connect WebSocket first
      setWsConnecting(true);
      await wsControls.connect();
      setWsConnecting(false);

      // Start recording
      await recorderControls.startRecording();

      if (onRecordingStart) {
        onRecordingStart();
      }
    } catch (error) {
      console.error('Failed to start recording:', error);
      setWsConnecting(false);
      wsControls.disconnect();

      if (onError && error instanceof Error) {
        onError(error);
      }
    }
  }

  /**
   * Stop recording
   */
  function handleStopRecording() {
    recorderControls.stopRecording();
    // WebSocket will be disconnected by onRecordingComplete callback
  }

  /**
   * Pause/Resume recording
   */
  async function handlePauseResume() {
    if (recorderState.isPaused) {
      // Reconnect WebSocket if needed
      if (!wsControls.isConnected()) {
        try {
          await wsControls.connect();
        } catch (error) {
          console.error('Failed to reconnect WebSocket:', error);
          if (onError && error instanceof Error) {
            onError(error);
          }
          return;
        }
      }
      recorderControls.resumeRecording();
    } else {
      recorderControls.pauseRecording();
    }
  }

  /**
   * Format recording time as MM:SS
   */
  function formatTime(seconds: number): string {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  }

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (recorderState.isRecording) {
        recorderControls.stopRecording();
      }
      wsControls.disconnect();
    };
  }, []);

  return (
    <div className="card space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-bold text-gray-900">Recording</h2>
        {recorderState.isRecording && (
          <div className="flex items-center gap-2">
            <div className="w-3 h-3 bg-red-500 rounded-full animate-pulse"></div>
            <span className="text-lg font-mono font-semibold text-gray-900">
              {formatTime(recorderState.recordingTime)}
            </span>
          </div>
        )}
      </div>

      {/* Audio Visualizer */}
      {recorderState.isRecording && (
        <AudioVisualizer
          mediaStream={mediaStream}
          isActive={!recorderState.isPaused}
          height={60}
        />
      )}

      {/* Recording Controls */}
      <div className="flex items-center justify-center gap-3">
        {!recorderState.isRecording ? (
          <button
            onClick={handleStartRecording}
            disabled={wsConnecting}
            className="btn-primary flex items-center gap-2 px-6 py-3 text-lg"
          >
            {wsConnecting ? (
              <>
                <Loader2 className="w-6 h-6 animate-spin" />
                Connecting...
              </>
            ) : (
              <>
                <Mic className="w-6 h-6" />
                Start Recording
              </>
            )}
          </button>
        ) : (
          <>
            <button
              onClick={handlePauseResume}
              className="btn-secondary flex items-center gap-2 px-4 py-2"
            >
              {recorderState.isPaused ? (
                <>
                  <Play className="w-5 h-5" />
                  Resume
                </>
              ) : (
                <>
                  <Pause className="w-5 h-5" />
                  Pause
                </>
              )}
            </button>

            <button
              onClick={handleStopRecording}
              className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition-colors duration-200 font-medium flex items-center gap-2"
            >
              <Square className="w-5 h-5" />
              Stop Recording
            </button>
          </>
        )}
      </div>

      {/* Status Messages */}
      <div className="space-y-2 text-sm">
        {recorderState.error && (
          <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {recorderState.error}
          </div>
        )}

        {wsState.error && recorderState.isRecording && (
          <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-red-700">
            WebSocket: {wsState.error}
          </div>
        )}

        {wsMessage && !recorderState.isRecording && (
          <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg text-blue-700">
            {wsMessage}
          </div>
        )}

        {recorderState.isRecording && (
          <div className="flex items-center justify-between text-gray-600">
            <div className="flex items-center gap-2">
              {wsState.isConnected ? (
                <>
                  <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                  <span>Streaming to server</span>
                </>
              ) : (
                <>
                  <div className="w-2 h-2 bg-red-500 rounded-full"></div>
                  <span>Not connected</span>
                </>
              )}
            </div>
            <div className="text-xs">
              {wsState.messagesSent} chunks sent ({(wsState.bytesSent / 1024).toFixed(1)} KB)
            </div>
          </div>
        )}

        {recorderState.isPaused && (
          <div className="p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-yellow-700 flex items-center gap-2">
            <MicOff className="w-4 h-4" />
            Recording paused
          </div>
        )}
      </div>

      {/* Microphone Permission Info */}
      {!recorderState.isRecording && !recorderState.error && (
        <div className="text-xs text-gray-500 text-center">
          Click "Start Recording" to begin. Your browser will request microphone access.
        </div>
      )}
    </div>
  );
}

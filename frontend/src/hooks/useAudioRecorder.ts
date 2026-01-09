import { useState, useRef, useCallback } from 'react';

export interface AudioRecorderState {
  isRecording: boolean;
  isPaused: boolean;
  recordingTime: number;
  error: string | null;
}

export interface AudioRecorderControls {
  startRecording: () => Promise<void>;
  stopRecording: () => void;
  pauseRecording: () => void;
  resumeRecording: () => void;
}

export interface UseAudioRecorderOptions {
  onAudioData?: (chunk: Blob) => void;
  onError?: (error: Error) => void;
  onRecordingComplete?: () => void;
  mimeType?: string;
  timeslice?: number; // Milliseconds between dataavailable events
}

export interface UseAudioRecorderResult {
  state: AudioRecorderState;
  controls: AudioRecorderControls;
  mediaStream: MediaStream | null;
}

/**
 * Hook for managing audio recording with MediaRecorder API
 */
export function useAudioRecorder(
  options: UseAudioRecorderOptions = {}
): UseAudioRecorderResult {
  const {
    onAudioData,
    onError,
    onRecordingComplete,
    mimeType = 'audio/webm;codecs=opus',
    timeslice = 1000, // Send chunks every 1 second
  } = options;

  const [state, setState] = useState<AudioRecorderState>({
    isRecording: false,
    isPaused: false,
    recordingTime: 0,
    error: null,
  });

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const timerIntervalRef = useRef<number | null>(null);

  /**
   * Start recording audio from microphone
   */
  const startRecording = useCallback(async () => {
    try {
      // Request microphone access
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      mediaStreamRef.current = stream;

      // Check if the browser supports the requested MIME type
      const supportedMimeType = MediaRecorder.isTypeSupported(mimeType)
        ? mimeType
        : 'audio/webm'; // Fallback

      // Create MediaRecorder instance
      const mediaRecorder = new MediaRecorder(stream, {
        mimeType: supportedMimeType,
      });

      mediaRecorderRef.current = mediaRecorder;

      // Handle data available (audio chunks)
      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0 && onAudioData) {
          onAudioData(event.data);
        }
      };

      // Handle recording stop
      mediaRecorder.onstop = () => {
        // Stop all tracks in the media stream
        if (mediaStreamRef.current) {
          mediaStreamRef.current.getTracks().forEach((track) => track.stop());
          mediaStreamRef.current = null;
        }

        // Clear timer
        if (timerIntervalRef.current) {
          clearInterval(timerIntervalRef.current);
          timerIntervalRef.current = null;
        }

        setState((prev) => ({
          ...prev,
          isRecording: false,
          isPaused: false,
          recordingTime: 0,
        }));

        if (onRecordingComplete) {
          onRecordingComplete();
        }
      };

      // Handle errors
      mediaRecorder.onerror = (event) => {
        const error = new Error(`MediaRecorder error: ${event}`);
        setState((prev) => ({ ...prev, error: error.message }));
        if (onError) {
          onError(error);
        }
      };

      // Start recording
      mediaRecorder.start(timeslice);

      // Start timer
      timerIntervalRef.current = window.setInterval(() => {
        setState((prev) => ({
          ...prev,
          recordingTime: prev.recordingTime + 1,
        }));
      }, 1000);

      setState({
        isRecording: true,
        isPaused: false,
        recordingTime: 0,
        error: null,
      });
    } catch (error) {
      const err = error instanceof Error ? error : new Error('Failed to access microphone');
      setState((prev) => ({
        ...prev,
        error: err.message,
      }));

      if (onError) {
        onError(err);
      }
    }
  }, [mimeType, timeslice, onAudioData, onError, onRecordingComplete]);

  /**
   * Stop recording
   */
  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording) {
      mediaRecorderRef.current.stop();
    }
  }, [state.isRecording]);

  /**
   * Pause recording
   */
  const pauseRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording && !state.isPaused) {
      mediaRecorderRef.current.pause();

      // Pause timer
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }

      setState((prev) => ({ ...prev, isPaused: true }));
    }
  }, [state.isRecording, state.isPaused]);

  /**
   * Resume recording
   */
  const resumeRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording && state.isPaused) {
      mediaRecorderRef.current.resume();

      // Resume timer
      timerIntervalRef.current = window.setInterval(() => {
        setState((prev) => ({
          ...prev,
          recordingTime: prev.recordingTime + 1,
        }));
      }, 1000);

      setState((prev) => ({ ...prev, isPaused: false }));
    }
  }, [state.isRecording, state.isPaused]);

  return {
    state,
    controls: {
      startRecording,
      stopRecording,
      pauseRecording,
      resumeRecording,
    },
    mediaStream: mediaStreamRef.current,
  };
}

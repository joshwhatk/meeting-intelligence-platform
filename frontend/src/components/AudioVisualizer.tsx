import { useEffect, useRef } from 'react';

export interface AudioVisualizerProps {
  mediaStream: MediaStream | null;
  isActive?: boolean;
  height?: number;
  barCount?: number;
  barColor?: string;
  barGap?: number;
}

/**
 * Audio visualizer component that displays real-time audio levels
 */
export default function AudioVisualizer({
  mediaStream,
  isActive = true,
  height = 60,
  barCount = 40,
  barColor = '#0ea5e9',
  barGap = 2,
}: AudioVisualizerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationFrameRef = useRef<number | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    if (!mediaStream || !isActive) {
      // Clean up
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
        animationFrameRef.current = null;
      }

      if (audioContextRef.current) {
        audioContextRef.current.close();
        audioContextRef.current = null;
      }

      analyserRef.current = null;

      // Clear canvas
      if (canvasRef.current) {
        const canvas = canvasRef.current;
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
        }
      }

      return;
    }

    // Set up audio context and analyser
    const audioContext = new AudioContext();
    audioContextRef.current = audioContext;

    const analyser = audioContext.createAnalyser();
    analyser.fftSize = 256;
    analyserRef.current = analyser;

    const source = audioContext.createMediaStreamSource(mediaStream);
    source.connect(analyser);

    // Start visualization
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const bufferLength = analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    function draw() {
      if (!analyserRef.current || !canvasRef.current || !ctx) return;

      animationFrameRef.current = requestAnimationFrame(draw);

      analyserRef.current.getByteFrequencyData(dataArray);

      // Clear canvas
      ctx.fillStyle = 'rgb(249, 250, 251)'; // bg-gray-50
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Calculate bar width
      const barWidth = (canvas.width - (barCount - 1) * barGap) / barCount;

      // Draw bars
      for (let i = 0; i < barCount; i++) {
        // Sample data array evenly
        const dataIndex = Math.floor((i / barCount) * bufferLength);
        const value = dataArray[dataIndex];

        // Calculate bar height (0 to canvas height)
        const barHeight = (value / 255) * canvas.height;

        // X position
        const x = i * (barWidth + barGap);

        // Y position (center the bars vertically)
        const y = (canvas.height - barHeight) / 2;

        // Draw bar
        ctx.fillStyle = barColor;
        ctx.fillRect(x, y, barWidth, barHeight);
      }
    }

    draw();

    // Cleanup
    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }

      if (audioContextRef.current) {
        audioContextRef.current.close();
      }
    };
  }, [mediaStream, isActive, barCount, barColor, barGap]);

  return (
    <canvas
      ref={canvasRef}
      width={600}
      height={height}
      className="w-full rounded-lg bg-gray-50"
      style={{ height: `${height}px` }}
    />
  );
}

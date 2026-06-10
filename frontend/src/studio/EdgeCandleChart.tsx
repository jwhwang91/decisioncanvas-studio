'use client';

import { useEffect, useRef, useState } from 'react';
import {
  createChart,
  ColorType,
  CrosshairMode,
  type CandlestickData,
  type IChartApi,
  type ISeriesApi,
  type MouseEventParams,
  type UTCTimestamp,
} from 'lightweight-charts';

export type ChartCandle = { o: number; h: number; l: number; c: number; v?: number; t?: number };

type Props = {
  candles: ChartCandle[];
  symbol?: string;
  timeframe?: string;
  live?: boolean;
  source?: string; // "binance" | "mock" | "mock-fallback"
};

// Mock candles carry no timestamps, so synthesise a deterministic ascending axis from the
// timeframe. Anchored to a fixed epoch so the chart is stable across re-renders.
const TF_SECONDS: Record<string, number> = {
  '1m': 60, '3m': 180, '5m': 300, '15m': 900, '30m': 1800,
  '1h': 3600, '2h': 7200, '4h': 14400, '6h': 21600, '12h': 43200, '1d': 86400,
};
const ANCHOR = 1704067200; // 2024-01-01T00:00:00Z

function stepFor(timeframe?: string): number {
  return TF_SECONDS[timeframe ?? '1h'] ?? 3600;
}

function toSeries(candles: ChartCandle[], timeframe?: string): CandlestickData[] {
  const step = stepFor(timeframe);
  return candles.map((c, i) => ({
    // Real exchange candles carry an open time (ms); fall back to a synthetic axis for mock.
    time: (c.t != null && Number.isFinite(c.t) ? Math.floor(c.t / 1000) : ANCHOR + i * step) as UTCTimestamp,
    open: c.o, high: c.h, low: c.l, close: c.c,
  }));
}

function fmt(n: number): string {
  if (!Number.isFinite(n)) return '—';
  const abs = Math.abs(n);
  const digits = abs >= 1000 ? 2 : abs >= 1 ? 4 : 6;
  return n.toFixed(digits);
}

export default function EdgeCandleChart({ candles, symbol, timeframe, live, source }: Props) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const fittedRef = useRef(false);
  const [hover, setHover] = useState<ChartCandle | null>(null);

  // Create the chart once. Re-created only if the timeframe (time axis) changes — NOT on
  // every data tick, so live updates don't flicker or reset the user's zoom/pan.
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;

    const chart = createChart(el, {
      layout: { background: { type: ColorType.Solid, color: '#0e0e17' }, textColor: '#7a7aa0', fontSize: 10 },
      grid: { vertLines: { color: '#1a1a2a' }, horzLines: { color: '#1a1a2a' } },
      rightPriceScale: { borderColor: '#2a2a40' },
      timeScale: { borderColor: '#2a2a40', timeVisible: true, secondsVisible: false },
      crosshair: { mode: CrosshairMode.Normal }, // crosshair + scroll-zoom + drag-pan are built in
      width: el.clientWidth || 360,
      height: el.clientHeight || 220,
    });
    const series = chart.addCandlestickSeries({
      upColor: '#3bd18f', downColor: '#ff5570', borderVisible: false,
      wickUpColor: '#3bd18f', wickDownColor: '#ff5570',
    });
    chartRef.current = chart;
    seriesRef.current = series;
    fittedRef.current = false;

    const onMove = (param: MouseEventParams) => {
      const point = param.seriesData.get(series) as CandlestickData | undefined;
      setHover(point ? { o: point.open, h: point.high, l: point.low, c: point.close } : null);
    };
    chart.subscribeCrosshairMove(onMove);

    const ro = new ResizeObserver(() => {
      if (el.clientWidth > 0 && el.clientHeight > 0) {
        chart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [timeframe]);

  // Push data on every change (initial load + each live tick) without rebuilding the chart.
  // Only auto-fit on the first load so live appends scroll naturally and zoom/pan persists.
  useEffect(() => {
    const series = seriesRef.current;
    if (!series || candles.length === 0) return;
    series.setData(toSeries(candles, timeframe));
    if (!fittedRef.current) {
      chartRef.current?.timeScale().fitContent();
      fittedRef.current = true;
    }
  }, [candles, timeframe]);

  const legend = hover ?? candles[candles.length - 1] ?? null;
  const up = legend ? legend.c >= legend.o : true;
  const accent = up ? '#3bd18f' : '#ff5570';

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      <div ref={wrapRef} style={{ position: 'absolute', inset: 0 }} />
      {legend && (
        <div
          style={{
            position: 'absolute', top: 6, left: 8, pointerEvents: 'none', zIndex: 2,
            display: 'flex', gap: 9, flexWrap: 'wrap', alignItems: 'baseline',
            fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: '0.66rem',
            color: '#8a8ab0', textShadow: '0 1px 3px rgba(0,0,0,.85)',
          }}
        >
          <span style={{ color: '#cdd6f4', fontWeight: 700 }}>
            {(symbol || 'MARKET')}{timeframe ? ` · ${timeframe}` : ''}
          </span>
          {live && source === 'binance' && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: '#3bd18f' }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#3bd18f', boxShadow: '0 0 6px #3bd18f' }} />
              LIVE
            </span>
          )}
          {source === 'binance' ? (
            <span style={{ color: '#71a7ff' }}>Binance</span>
          ) : (
            <span style={{ color: '#f5b84b' }}>
              {source === 'mock-fallback' ? 'MOCK (Binance unreachable)' : 'MOCK data'}
            </span>
          )}
          <span>O <b style={{ color: accent }}>{fmt(legend.o)}</b></span>
          <span>H <b style={{ color: accent }}>{fmt(legend.h)}</b></span>
          <span>L <b style={{ color: accent }}>{fmt(legend.l)}</b></span>
          <span>C <b style={{ color: accent }}>{fmt(legend.c)}</b></span>
        </div>
      )}
    </div>
  );
}

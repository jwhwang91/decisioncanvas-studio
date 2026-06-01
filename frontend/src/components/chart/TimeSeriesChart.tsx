'use client';

import { useEffect, useRef } from 'react';
import { createChart, ColorType, LineStyle } from 'lightweight-charts';
import type { Candle, Annotation } from '@/types/market';

type PriceLevel = { entry: { price: number }; stop_loss: { price: number }; take_profits: { price: number }[] };

type Props = {
  candles: Candle[];
  annotations: Annotation[];
  setup?: PriceLevel | null;
};

function severityShape(severity: Annotation['severity']) {
  if (severity === 'danger') return 'arrowDown' as const;
  if (severity === 'success') return 'arrowUp' as const;
  return 'circle' as const;
}


function severityColor(severity: Annotation['severity']) {
  if (severity === 'danger') return '#ff5570';
  if (severity === 'success') return '#3bd18f';
  if (severity === 'warning') return '#f5b84b';
  return '#71a7ff';
}

function severityPosition(severity: Annotation['severity']) {
  if (severity === 'danger') return 'aboveBar' as const;
  if (severity === 'success') return 'belowBar' as const;
  return 'inBar' as const;
}

export default function TimeSeriesChart({ candles, annotations, setup }: Props) {
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!ref.current || candles.length === 0) return;

    const chart = createChart(ref.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#080b12' },
        textColor: '#91a1b8',
      },
      grid: {
        vertLines: { color: '#131a27' },
        horzLines: { color: '#131a27' },
      },
      rightPriceScale: { borderColor: '#263244' },
      timeScale: { borderColor: '#263244', timeVisible: true, secondsVisible: false },
      width: ref.current.clientWidth,
      height: ref.current.clientHeight,
    });

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#3bd18f',
      downColor: '#ff5570',
      borderVisible: false,
      wickUpColor: '#3bd18f',
      wickDownColor: '#ff5570',
    });

    candleSeries.setData(
      candles.map((c) => ({
        time: c.time as never,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      })),
    );

    const markers = annotations
      .filter((a) => a.price !== undefined)
      .map((a) => ({
        time: a.time as never,
        position: severityPosition(a.severity),
        shape: severityShape(a.severity),
        text: a.label,
        color: severityColor(a.severity),
      }));
    candleSeries.setMarkers(markers);

    if (setup) {
      candleSeries.createPriceLine({
        price: setup.entry.price,
        color: '#71a7ff',
        title: 'Entry',
        lineWidth: 1,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
      });
      candleSeries.createPriceLine({
        price: setup.stop_loss.price,
        color: '#ff5570',
        title: 'SL',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
      });
      setup.take_profits.forEach((tp, idx) => {
        candleSeries.createPriceLine({
          price: tp.price,
          color: '#3bd18f',
          title: `TP${idx + 1}`,
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
        });
      });
    }

    chart.timeScale().fitContent();

    const handleResize = () => {
      if (!ref.current) return;
      chart.applyOptions({ width: ref.current.clientWidth, height: ref.current.clientHeight });
    };
    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, [candles, annotations, setup]);

  return <div className="chartBox" ref={ref} />;
}

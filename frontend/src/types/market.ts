export type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type Annotation = {
  id: string;
  symbol: string;
  time: number;
  timeframe: string;
  type: string;
  price?: number | null;
  severity: 'info' | 'success' | 'warning' | 'danger';
  label: string;
  message: string;
};

export type MarketResponse = {
  symbol: string;
  timeframe: string;
  candles: Candle[];
};

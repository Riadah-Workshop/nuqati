import { useMemo } from 'react';
import { encodeQr, qrPath, qrSide } from './qrEncoder';

/** A QR code drawn as inline SVG (black on white with its quiet zone), so it prints sharp at any size and nothing is fetched. */
export default function QrCode({ text, label, className }: { text: string; label: string; className?: string }) {
  const code = useMemo(() => { try { return encodeQr(text); } catch { return null; } }, [text]);
  if (!code) return null;
  const side = qrSide(code);
  return <svg className={className} viewBox={`0 0 ${side} ${side}`} role="img" aria-label={label} shapeRendering="crispEdges" data-qr-version={code.version} data-qr-size={code.size}>
    <rect width={side} height={side} fill="#ffffff" />
    <path d={qrPath(code)} fill="#000000" />
  </svg>;
}

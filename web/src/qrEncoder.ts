// A small QR Code encoder (ISO/IEC 18004), written for the printed certificate: the page carries a QR code that opens the public
// "check this certificate" page. Byte mode, error-correction level M (about 15 % of the code can be damaged or smudged and it still
// reads), versions 1 to 15 (up to 270 characters), all eight masks tried and the best chosen.
//
// No imports on purpose: web/tests/qr_encoder.test.ts runs this file with plain Node. The printed code is drawn by src/QrCode.tsx as
// inline SVG, so nothing is fetched and nothing leaves the page (no third-party QR service ever sees a certificate number).
//
// The method (and the tables for level M) follow the public description in ISO/IEC 18004 and the widely used reference
// implementation by Project Nayuki (MIT licence). Whether a phone can read the output was checked with an independent decoder
// (OpenCV) for every version and a few hundred strings when this file was written; web/tests/qr_encoder.test.ts keeps a golden matrix.

export type QrCode = {
  version: number;      // 1 to 15
  size: number;         // modules per side: 17 + 4 * version
  mask: number;         // 0 to 7, the mask that was applied
  modules: boolean[][]; // modules[y][x], true = dark
};

export const QR_MAX_VERSION = 15;
// error-correction codewords per block and number of blocks, level M, index = version (index 0 unused)
const ECC_PER_BLOCK_M = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24];
const BLOCKS_M = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10];
const ECC_FORMAT_BITS_M = 0; // level M is 00 in the format information
const PAD_BYTES = [0xec, 0x11];

function rawDataModules(version: number): number {
  let result = (16 * version + 128) * version + 64;
  if (version >= 2) {
    const align = Math.floor(version / 7) + 2;
    result -= (25 * align - 10) * align - 55;
    if (version >= 7) result -= 36;
  }
  return result;
}

function dataCodewords(version: number): number {
  return Math.floor(rawDataModules(version) / 8) - ECC_PER_BLOCK_M[version] * BLOCKS_M[version];
}

/** How many bytes of text one code of this version holds (byte mode, level M). */
export function capacityBytes(version: number): number {
  const countBits = version < 10 ? 8 : 16;
  return Math.floor((dataCodewords(version) * 8 - 4 - countBits) / 8);
}

// ---- Reed-Solomon over GF(2^8) with the polynomial x^8 + x^4 + x^3 + x^2 + 1 --------------------------------------------------

function gfMultiply(x: number, y: number): number {
  let z = 0;
  for (let i = 7; i >= 0; i--) {
    z = (z << 1) ^ ((z >>> 7) * 0x11d);
    z ^= ((y >>> i) & 1) * x;
  }
  return z;
}

function rsDivisor(degree: number): number[] {
  const result = new Array<number>(degree).fill(0);
  result[degree - 1] = 1;
  let root = 1;
  for (let i = 0; i < degree; i++) {
    for (let j = 0; j < result.length; j++) {
      result[j] = gfMultiply(result[j], root);
      if (j + 1 < result.length) result[j] ^= result[j + 1];
    }
    root = gfMultiply(root, 0x02);
  }
  return result;
}

function rsRemainder(data: number[], divisor: number[]): number[] {
  const result = divisor.map(() => 0);
  for (const byte of data) {
    const factor = byte ^ (result.shift() as number);
    result.push(0);
    divisor.forEach((coefficient, i) => { result[i] ^= gfMultiply(coefficient, factor); });
  }
  return result;
}

/** The error-correction bytes of one block of data (exported so the test can check them against the values printed in the standard). */
export function eccBytes(data: number[], count: number): number[] {
  return rsRemainder(data, rsDivisor(count));
}

// ---- the data -------------------------------------------------------------------------------------------------------------------

function utf8(text: string): number[] {
  return Array.from(new TextEncoder().encode(text));
}

function dataBytes(bytes: number[], version: number): number[] {
  const bits: number[] = [];
  const put = (value: number, length: number) => { for (let i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1); };
  put(0b0100, 4);                       // byte mode
  put(bytes.length, version < 10 ? 8 : 16);
  for (const byte of bytes) put(byte, 8);
  const capacityBits = dataCodewords(version) * 8;
  put(0, Math.min(4, capacityBits - bits.length)); // terminator
  while (bits.length % 8 !== 0) bits.push(0);
  const out: number[] = [];
  for (let i = 0; i < bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0; out.length < dataCodewords(version); pad ^= 1) out.push(PAD_BYTES[pad]);
  return out;
}

function interleaved(data: number[], version: number): number[] {
  const blocks = BLOCKS_M[version];
  const eccLength = ECC_PER_BLOCK_M[version];
  const rawCodewords = Math.floor(rawDataModules(version) / 8);
  const shortBlocks = blocks - (rawCodewords % blocks);
  const shortLength = Math.floor(rawCodewords / blocks);
  const divisor = rsDivisor(eccLength);
  const all: number[][] = [];
  for (let i = 0, k = 0; i < blocks; i++) {
    const block = data.slice(k, k + shortLength - eccLength + (i < shortBlocks ? 0 : 1));
    k += block.length;
    const ecc = rsRemainder(block, divisor);
    if (i < shortBlocks) block.push(0); // a placeholder so that every block has the same length; it is skipped below
    all.push(block.concat(ecc));
  }
  const result: number[] = [];
  for (let i = 0; i < all[0].length; i++) {
    all.forEach((block, j) => { if (i !== shortLength - eccLength || j >= shortBlocks) result.push(block[i]); });
  }
  return result;
}

// ---- the picture ----------------------------------------------------------------------------------------------------------------

const bit = (value: number, index: number) => ((value >>> index) & 1) !== 0;

class Grid {
  readonly version: number;
  readonly size: number;
  readonly modules: boolean[][];
  readonly reserved: boolean[][];

  constructor(version: number) {
    this.version = version;
    this.size = version * 4 + 17;
    this.modules = Array.from({ length: this.size }, () => new Array<boolean>(this.size).fill(false));
    this.reserved = Array.from({ length: this.size }, () => new Array<boolean>(this.size).fill(false));
    this.drawFunctionPatterns();
  }

  private setFunction(x: number, y: number, dark: boolean) {
    this.modules[y][x] = dark;
    this.reserved[y][x] = true;
  }

  private drawFunctionPatterns() {
    for (let i = 0; i < this.size; i++) { this.setFunction(6, i, i % 2 === 0); this.setFunction(i, 6, i % 2 === 0); }
    this.drawFinder(3, 3); this.drawFinder(this.size - 4, 3); this.drawFinder(3, this.size - 4);
    const positions = this.alignmentPositions();
    const n = positions.length;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        if (!((i === 0 && j === 0) || (i === 0 && j === n - 1) || (i === n - 1 && j === 0))) this.drawAlignment(positions[i], positions[j]);
      }
    }
    this.drawFormat(0);
    this.drawVersion();
  }

  private drawFinder(x: number, y: number) {
    for (let dy = -4; dy <= 4; dy++) {
      for (let dx = -4; dx <= 4; dx++) {
        const distance = Math.max(Math.abs(dx), Math.abs(dy));
        const xx = x + dx; const yy = y + dy;
        if (xx >= 0 && xx < this.size && yy >= 0 && yy < this.size) this.setFunction(xx, yy, distance !== 2 && distance !== 4);
      }
    }
  }

  private drawAlignment(x: number, y: number) {
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) this.setFunction(x + dx, y + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }

  private alignmentPositions(): number[] {
    if (this.version === 1) return [];
    const count = Math.floor(this.version / 7) + 2;
    const step = Math.ceil((this.version * 4 + 4) / (count * 2 - 2)) * 2;
    const result = [6];
    for (let position = this.size - 7; result.length < count; position -= step) result.splice(1, 0, position);
    return result;
  }

  drawFormat(mask: number) {
    const data = (ECC_FORMAT_BITS_M << 3) | mask;
    let remainder = data;
    for (let i = 0; i < 10; i++) remainder = (remainder << 1) ^ ((remainder >>> 9) * 0x537);
    const bits = ((data << 10) | remainder) ^ 0x5412;
    for (let i = 0; i <= 5; i++) this.setFunction(8, i, bit(bits, i));
    this.setFunction(8, 7, bit(bits, 6));
    this.setFunction(8, 8, bit(bits, 7));
    this.setFunction(7, 8, bit(bits, 8));
    for (let i = 9; i < 15; i++) this.setFunction(14 - i, 8, bit(bits, i));
    for (let i = 0; i < 8; i++) this.setFunction(this.size - 1 - i, 8, bit(bits, i));
    for (let i = 8; i < 15; i++) this.setFunction(8, this.size - 15 + i, bit(bits, i));
    this.setFunction(8, this.size - 8, true); // the one module that is always dark
  }

  private drawVersion() {
    if (this.version < 7) return;
    let remainder = this.version;
    for (let i = 0; i < 12; i++) remainder = (remainder << 1) ^ ((remainder >>> 11) * 0x1f25);
    const bits = (this.version << 12) | remainder;
    for (let i = 0; i < 18; i++) {
      const dark = bit(bits, i);
      const a = this.size - 11 + (i % 3);
      const b = Math.floor(i / 3);
      this.setFunction(a, b, dark);
      this.setFunction(b, a, dark);
    }
  }

  drawCodewords(data: number[]) {
    let i = 0;
    for (let right = this.size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let vertical = 0; vertical < this.size; vertical++) {
        for (let j = 0; j < 2; j++) {
          const x = right - j;
          const upward = ((right + 1) & 2) === 0;
          const y = upward ? this.size - 1 - vertical : vertical;
          if (!this.reserved[y][x] && i < data.length * 8) {
            this.modules[y][x] = bit(data[i >>> 3], 7 - (i & 7));
            i++;
          }
        }
      }
    }
  }

  applyMask(mask: number) {
    for (let y = 0; y < this.size; y++) {
      for (let x = 0; x < this.size; x++) {
        let invert: boolean;
        switch (mask) {
          case 0: invert = (x + y) % 2 === 0; break;
          case 1: invert = y % 2 === 0; break;
          case 2: invert = x % 3 === 0; break;
          case 3: invert = (x + y) % 3 === 0; break;
          case 4: invert = (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0; break;
          case 5: invert = ((x * y) % 2) + ((x * y) % 3) === 0; break;
          case 6: invert = ((((x * y) % 2) + ((x * y) % 3)) % 2) === 0; break;
          default: invert = ((((x + y) % 2) + ((x * y) % 3)) % 2) === 0; break;
        }
        if (!this.reserved[y][x] && invert) this.modules[y][x] = !this.modules[y][x];
      }
    }
  }

  /** The standard's four penalty rules; the mask with the lowest total is the one that scans most reliably. */
  penalty(): number {
    const n = this.size;
    const at = (x: number, y: number) => this.modules[y][x];
    let total = 0;
    // 1. runs of five or more modules of one colour in a row or column
    for (const horizontal of [true, false]) {
      for (let a = 0; a < n; a++) {
        let run = 1;
        for (let b = 1; b < n; b++) {
          const same = horizontal ? at(b, a) === at(b - 1, a) : at(a, b) === at(a, b - 1);
          if (same) run++;
          else { if (run >= 5) total += 3 + (run - 5); run = 1; }
        }
        if (run >= 5) total += 3 + (run - 5);
      }
    }
    // 2. blocks of 2 x 2 modules of one colour
    for (let y = 0; y < n - 1; y++) for (let x = 0; x < n - 1; x++) {
      const c = at(x, y);
      if (c === at(x + 1, y) && c === at(x, y + 1) && c === at(x + 1, y + 1)) total += 3;
    }
    // 3. patterns that look like a finder pattern (dark-light-dark-dark-dark-light-dark) with four light modules beside it
    const finderA = [true, false, true, true, true, false, true, false, false, false, false];
    const finderB = [false, false, false, false, true, false, true, true, true, false, true];
    for (const horizontal of [true, false]) {
      for (let a = 0; a < n; a++) {
        for (let b = 0; b + 11 <= n; b++) {
          let matchA = true; let matchB = true;
          for (let k = 0; k < 11 && (matchA || matchB); k++) {
            const value = horizontal ? at(b + k, a) : at(a, b + k);
            if (value !== finderA[k]) matchA = false;
            if (value !== finderB[k]) matchB = false;
          }
          if (matchA) total += 40;
          if (matchB) total += 40;
        }
      }
    }
    // 4. the share of dark modules should be close to one half
    let dark = 0;
    for (const row of this.modules) for (const cell of row) if (cell) dark++;
    const all = n * n;
    total += (Math.ceil(Math.abs(dark * 20 - all * 10) / all) - 1) * 10;
    return total;
  }
}

/** Encode text (UTF-8) as a QR code, level M. Throws when it does not fit in 15 versions (about 330 bytes). `forceMask` is for tests. */
export function encodeQr(text: string, forceMask?: number): QrCode {
  const bytes = utf8(text);
  let version = 1;
  while (version <= QR_MAX_VERSION && bytes.length > capacityBytes(version)) version++;
  if (version > QR_MAX_VERSION) throw new Error(`QR code: ${bytes.length} bytes do not fit (at most ${capacityBytes(QR_MAX_VERSION)})`);
  const grid = new Grid(version);
  grid.drawCodewords(interleaved(dataBytes(bytes, version), version));
  let best = 0; let bestPenalty = Infinity;
  for (let mask = 0; mask < 8 && forceMask === undefined; mask++) {
    grid.applyMask(mask);
    grid.drawFormat(mask);
    const penalty = grid.penalty();
    if (penalty < bestPenalty) { best = mask; bestPenalty = penalty; }
    grid.applyMask(mask); // the same mask again takes it off
  }
  if (forceMask !== undefined) best = forceMask; // for tests: every mask must give a code that reads
  grid.applyMask(best);
  grid.drawFormat(best);
  return { version, size: grid.size, mask: best, modules: grid.modules };
}

/** One SVG path for the dark modules (each row's runs become one rectangle), with a quiet zone of `quiet` light modules all around. */
export function qrPath(code: QrCode, quiet = 4): string {
  const parts: string[] = [];
  for (let y = 0; y < code.size; y++) {
    for (let x = 0; x < code.size; x++) {
      if (!code.modules[y][x]) continue;
      let end = x;
      while (end + 1 < code.size && code.modules[y][end + 1]) end++;
      parts.push(`M${x + quiet} ${y + quiet}h${end - x + 1}v1h${x - end - 1}z`);
      x = end;
    }
  }
  return parts.join('');
}

/** The whole picture's side length in modules, quiet zone included. */
export function qrSide(code: QrCode, quiet = 4): number {
  return code.size + quiet * 2;
}

/** Rows of 0 and 1, one line per row (for tests and for the golden file). */
export function qrRows(code: QrCode): string[] {
  return code.modules.map((row) => row.map((cell) => (cell ? '1' : '0')).join(''));
}

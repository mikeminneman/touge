const paths = {
  next: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6-6-6 6 6 6",
  external: "M6 18 18 6M7 6h11v11",
  expand: "M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6",
  board: "M3 4h18v16H3zM9 4v16m6-16v16",
  play: "M6 4 20 12 6 20Z",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5",
};

export function icon(name) {
  return `<svg class="icon ${name}" viewBox="0 0 24 24" aria-hidden="true">
    <path d="${paths[name]}"/>
  </svg>`;
}

// Small technical sketches for the five milestone links.
function surface(dots) {
  const grid = Array.from({ length: 7 }, (_, i) =>
    Array.from({ length: 9 }, (_, j) => {
      const x = 4 + 4.25 * j + 3.5 * i;
      const y = 29 - 1.78 * j + 2.9 * i - 10 * Math.exp(-((i - 2) ** 2 + (j - 3) ** 2) / 5);
      return `${x.toFixed(1)} ${y.toFixed(1)}`;
    })
  );
  if (dots) return grid.flat().map(point =>
    `<circle transform="translate(${point})" r="1.4"/>`).join("");
  return [...grid, ...grid[0].map((_, j) => grid.map(row => row[j]))]
    .map(row => `<polyline points="${row.join(" ")}"/>`).join("");
}

const drawings = [
  `<g stroke="none" fill="currentColor">${surface(true)}</g>`,
  `<g stroke-width="1.25">${surface(false)}</g>`,
  `<path d="M8 38a24 24 0 1 1 48 0M15 35a17 17 0 1 1 34 0M32 9v6M15 16l4 5m30-5-4 5M8 30h7m34 0h7M28 34l16-12-9 16"/>
    <circle cx="31.5" cy="37" r="4" fill="currentColor"/>`,
  `<path d="M11 36C1 25 16 17 18 26s12 14 14 5c3-13-10-10-5-20 3-6 14-6 16 2s-5 10 1 16q4 5 11-1M54 29V7l8 4-8 4"/>
    <circle cx="11" cy="39" r="3.5" fill="currentColor"/>`,
  `<path d="m5 18 27-13 27 13-27 13ZM5 26l27 13 27-13M5 34l27 13 27-13M24 27q-1-7 9-9t6-9"/>`,
];

export function illustration(id) {
  return `<svg class="drawing" viewBox="0 0 64 50" aria-hidden="true">${drawings[id-1]}</svg>`;
}

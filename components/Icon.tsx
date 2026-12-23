/** Line icons drawn on a 24 grid with the cut corners of the brand lettering. */
const D = {
  talk: "M4 5h16v11l-3 3H9l-5 3z M8 10h8 M8 13.5h5",
  spaces: "M4 4h7v7H4z M13 4h7v7h-7z M4 13h7v7H4z M13 13h4l3 3v4h-7z",
  network: "M12 12L5 5 M12 12l7-7 M12 12v8 M12 9.5a2.5 2.5 0 1 1 0 5a2.5 2.5 0 0 1 0-5 M5 3.4a1.6 1.6 0 1 1 0 3.2a1.6 1.6 0 0 1 0-3.2 M19 3.4a1.6 1.6 0 1 1 0 3.2a1.6 1.6 0 0 1 0-3.2 M12 18.4a1.6 1.6 0 1 1 0 3.2a1.6 1.6 0 0 1 0-3.2",
  center: "M4 18a8.5 8.5 0 1 1 16 0 M12 16l4-6 M7 20h10",
  lab: "M3 19L12 4l9 15z M7.5 11.5h9 M12 4v7.5 M7.5 19l4.5-7.5L16.5 19",
  plus: "M12 5v14 M5 12h14",
  send: "M4 12L20 4l-5 16-4-6z M11 14l9-10",
  stop: "M7 7h10v10H7z",
  clip: "M8 12.5l6-6a3 3 0 0 1 4.3 4.3l-8 8a5 5 0 0 1-7-7l7.6-7.6",
  team: "M9 5.5a3 3 0 1 1 0 6a3 3 0 0 1 0-6 M3 19l1.5-4h9l1.5 4 M16 6.5a2.5 2.5 0 0 1 0 5 M17.5 15h2L21 19",
  menu: "M4 7h16 M4 12h16 M4 17h16",
  close: "M6 6l12 12 M18 6L6 18",
  trash: "M5 7h14 M9 7V4h6v3 M7 7l1 13h8l1-13",
  user: "M12 4.5a3.5 3.5 0 1 1 0 7a3.5 3.5 0 0 1 0-7 M5 20l2-5h10l2 5",
  file: "M6 3h8l4 4v14H6z M14 3v4h4 M9 12h6 M9 16h6",
  play: "M7 5l12 7-12 7z",
  sun: "M12 8a4 4 0 1 1 0 8a4 4 0 0 1 0-8 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M19 5l-2 2 M7 17l-2 2",
  moon: "M19 14.5A8 8 0 1 1 9.5 5a6.5 6.5 0 0 0 9.500 9.500z",
  project: "M4 20V9l8-5 8 5v11z M9 20v-7h6v7",
  scenarios: "M4 5h7v14H4z M13 5h7v14h-7z M6 15h3 M6 11h3 M15 15h3 M15 9h3",
  areas: "M4 20l8-16 8 16 M7.500 13h9 M12 4V2",
  download: "M12 4v11 M7 11l5 5 5-5 M5 20h14",
  upload: "M12 16V5 M7 9l5-5 5 5 M5 20h14",
  copy: "M8 8h11v12H8z M5 16V4h11",
} as const;
export type IconName = keyof typeof D;

export const Icon = ({ name, className = "size-5" }: { name: IconName; className?: string }) => (
  <svg viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="bevel" aria-hidden><path d={D[name]} /></svg>
);

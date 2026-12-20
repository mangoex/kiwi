"use client";

import {
  useEffect,
  useId,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
  type RefObject,
} from "react";
import {
  ArrowLeftToLine,
  ArrowRightFromLine,
  ChevronDown,
  ChevronRight,
  PanelsTopLeft,
  Search,
  X,
} from "lucide-react";
import { gsap } from "gsap";
import { Flip } from "gsap/Flip";
import { useGSAP } from "@gsap/react";

/**
 * Liquid Glass Expandable Sidebar. MIT. Troy Lorents / Automate Flows.
 * A glass sidebar that expands from an icon rail into searchable, grouped navigation.
 * The link list scrolls between the header and account so both remain reachable in short frames.
 * Supports nested links, light and dark themes, reduced motion, and optional hover auto-expand
 * with collapse-on-select and overlay layout mode for workspace/POS shells.
 * Set activeId from your current route. Links work without a client router.
 * Omit theme to use your host's semantic colors. Supply glass and accent to tune the material.
 * CSS glass remains available when SVG backdrop displacement is unavailable.
 */
const navigationStyles = `
.gn-scope {
  --gn-card: var(--color-card, Canvas);
  --gn-ink: var(--color-card-foreground, var(--color-foreground, CanvasText));
  --gn-muted: color-mix(in srgb, var(--gn-ink) 72%, var(--gn-card));
  --gn-accent: var(--color-primary, Highlight);
  --gn-ring: color-mix(in srgb, var(--color-ring, var(--gn-accent)) 45%, var(--gn-ink));
  --gn-line: var(--color-border, color-mix(in srgb, var(--gn-ink) 14%, var(--gn-card)));
  --gn-tint: var(--gn-card);
  --gn-edge-light: var(--color-glass-highlight, #ffffff);
  --gn-shadow: var(--color-glass-shadow, #0f172a);
  --gn-selection: color-mix(in srgb, var(--gn-accent) 14%, var(--gn-card));
  --gn-scrim: 72%;
  color: var(--gn-ink);
  font: inherit;
  min-inline-size: 0;
  max-inline-size: 100%;
}

.gn-scope[data-gn-theme="light"] { color-scheme: light; }
.gn-scope[data-gn-theme="dark"] { color-scheme: dark; }
.gn-scope[data-gn-theme] { --gn-card: Canvas; --gn-ink: CanvasText; --gn-ring: Highlight; }
.gn-scope *, .gn-scope *::before, .gn-scope *::after { box-sizing: border-box; }
.gn-scope [hidden] { display: none !important; }
.gn-scope a { color: inherit; text-decoration: none; }
.gn-scope button, .gn-scope input { font: inherit; color: inherit; }
.gn-scope button { cursor: pointer; }
.gn-scope :focus-visible {
  outline: 2px solid var(--gn-ring);
  outline-offset: 2px;
  box-shadow: 0 0 0 2px var(--gn-card);
}
.gn-scope ::selection { background: var(--gn-accent); color: var(--color-primary-foreground, HighlightText); }

.gn-material {
  --gn-face-light: 10%;
  background:
    linear-gradient(155deg, color-mix(in srgb, var(--gn-edge-light) var(--gn-face-light), transparent), transparent 46%),
    linear-gradient(color-mix(in srgb, var(--gn-card) var(--gn-scrim), transparent), color-mix(in srgb, var(--gn-card) var(--gn-scrim), transparent)),
    color-mix(in srgb, var(--gn-tint) calc(var(--gn-opacity) * 100%), transparent);
  -webkit-backdrop-filter: blur(var(--gn-blur)) saturate(var(--gn-saturation));
  backdrop-filter: blur(var(--gn-blur)) saturate(var(--gn-saturation)) var(--gn-displacement, blur(0px));
  mask-image: var(--gn-lens-mask, none);
  box-shadow:
    inset 0 0 0 .75px color-mix(in srgb, var(--gn-edge-light) calc(var(--gn-edge) * 64%), transparent),
    inset 0 1px 1.5px color-mix(in srgb, var(--gn-edge-light) calc(var(--gn-edge) * 96%), transparent),
    inset 0 -1px 1px color-mix(in srgb, var(--gn-edge-light) calc(var(--gn-edge) * 55%), transparent),
    inset 0 8px 14px -8px color-mix(in srgb, var(--gn-edge-light) calc(var(--gn-bend) * 70%), transparent),
    inset 0 -8px 12px -8px color-mix(in srgb, var(--gn-shadow) calc(var(--gn-bend) * 14%), transparent),
    0 18px 38px -18px color-mix(in srgb, var(--gn-shadow) 32%, transparent),
    0 2px 10px -2px color-mix(in srgb, var(--gn-shadow) 10%, transparent);
}

.gn-filter-defs { position: absolute; pointer-events: none; }
.gn-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {
  .gn-material { background: var(--gn-card); }
}
@media (prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active) {
  .gn-material {
    background: var(--gn-card);
    backdrop-filter: none;
    -webkit-backdrop-filter: none;
  }
}
@media (forced-colors: active) {
  .gn-material { border: 1px solid CanvasText; box-shadow: none; }
  .gn-scope :focus-visible { outline-color: Highlight; }
}

.gn-sidebar-slot {
  position: relative;
  flex: 0 0 84px;
  inline-size: 84px;
  block-size: 100%;
  z-index: 40;
}

.gn-sidebar-slot > .gn-scope {
  position: absolute;
  inset-block: 10px;
  inset-inline-start: 10px;
  display: flex;
  align-items: stretch;
  pointer-events: none;
}

.gn-sidebar-slot .gn-sidebar {
  pointer-events: auto;
  block-size: 100%;
  min-block-size: 0;
  max-block-size: 100%;
}

.gn-sidebar {
  --gn-muted: color-mix(in srgb, var(--gn-ink) 68%, var(--gn-card));
  --gn-sidebar-limit: max(212px, calc(100svh - var(--gn-sidebar-inset, 56px)));
  position: relative;
  inline-size: 260px;
  max-inline-size: calc(100vw - 20px);
  min-block-size: min(480px, var(--gn-sidebar-limit));
  max-block-size: var(--gn-sidebar-limit);
  padding: 12px;
  border-radius: 26px;
  display: flex;
  flex-direction: column;
  will-change: width, border-radius;
}
.gn-sidebar[data-height="full"] {
  block-size: 100%;
  min-block-size: 0;
  max-block-size: 100%;
}
.gn-sidebar-surface {
  --gn-face-light: 12%;
  position: absolute;
  inset: 0;
  border-radius: inherit;
  border: 1px solid color-mix(in srgb, var(--gn-edge-light) 70%, var(--gn-line));
  pointer-events: none;
}
.gn-sidebar > :not(.gn-sidebar-surface) { position: relative; }
.gn-sidebar[data-expanded="false"] { inline-size: 64px; padding-inline: 8px; border-radius: 28px; }
.gn-sidebar :is(button, input, a) { min-block-size: 42px; }
.gn-sidebar :is(button, a) { min-inline-size: 42px; touch-action: manipulation; }
.gn-sidebar-toggle,
.gn-sidebar-search button,
.gn-sidebar-disclosure {
  display: grid;
  place-items: center;
  background: transparent;
  border: 0;
  border-radius: 12px;
  inline-size: 36px;
  min-inline-size: 36px;
  min-block-size: 36px;
  padding: 0;
  flex: 0 0 36px;
  color: var(--gn-muted);
  transition: background-color 0.16s ease, color 0.16s ease;
}
.gn-sidebar :is(button, a):hover {
  background: color-mix(in srgb, var(--gn-ink) 5%, transparent);
}
.gn-sidebar :is(a, button, input):focus-visible { position: relative; z-index: 1; outline-offset: -2px; box-shadow: none; }
.gn-sidebar svg { inline-size: 19px; block-size: 19px; stroke-width: 1.85; flex: none; }

.gn-sidebar-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-block-end: 12px;
  margin-block-end: 6px;
  border-block-end: 1px solid color-mix(in srgb, var(--gn-line) 75%, transparent);
}
.gn-sidebar-brand .gn-sidebar-toggle { margin-inline-start: auto; }
.gn-sidebar[data-expanded="false"] .gn-sidebar-brand { flex-direction: column; gap: 6px; padding-block-end: 10px; }
.gn-sidebar[data-expanded="false"] .gn-sidebar-brand .gn-sidebar-toggle { margin: 0; }
.gn-sidebar-mark, .gn-sidebar-avatar {
  display: grid;
  place-items: center;
  flex: none;
  inline-size: 36px;
  block-size: 36px;
  border-radius: 12px;
  background: var(--gn-selection);
  color: var(--gn-accent);
  box-shadow: inset 0 1px 1px color-mix(in srgb, var(--gn-edge-light) 70%, transparent);
}
.gn-sidebar-mark img { inline-size: 26px; block-size: 26px; object-fit: contain; }
.gn-sidebar-brand-copy, .gn-sidebar-label { min-inline-size: 0; }
.gn-sidebar-brand-copy strong {
  display: block;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 1.05rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--gn-accent);
}
.gn-sidebar-label strong {
  display: block;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: .8125rem;
  font-weight: 700;
}
.gn-sidebar-brand-copy small, .gn-sidebar-account small {
  display: block;
  margin-block-start: 2px;
  color: var(--gn-muted);
  font-size: .7rem;
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
.gn-sidebar-search {
  min-inline-size: 0;
  display: flex;
  align-items: center;
  gap: 7px;
  margin-block-end: 12px;
  padding-inline-start: 10px;
  border: 1px solid var(--gn-line);
  border-radius: 13px;
  background: color-mix(in srgb, var(--gn-card) 42%, transparent);
}
.gn-sidebar-search input {
  inline-size: 100%;
  min-inline-size: 0;
  padding: 0 5px;
  background: transparent;
  border: 0;
  border-radius: 10px;
  font-size: .9rem;
}
.gn-sidebar-search input::placeholder { color: var(--gn-muted); opacity: 1; }
.gn-sidebar-search input::-webkit-search-cancel-button { display: none; }
.gn-sidebar-search button { margin-inline-start: -4px; }

.gn-sidebar-body {
  --gn-list-start-fade: 0px;
  --gn-list-end-fade: 0px;
  position: relative;
  flex: 1 1 auto;
  min-block-size: 0;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-width: thin;
  scrollbar-color: color-mix(in srgb, var(--gn-ink) 20%, transparent) transparent;
}
.gn-sidebar-body[data-scrollable="true"] {
  mask-image: linear-gradient(transparent, black var(--gn-list-start-fade),
    black calc(100% - var(--gn-list-end-fade)), transparent);
}
.gn-sidebar-body[data-scroll-start="true"] { --gn-list-start-fade: 12px; }
.gn-sidebar-body[data-scroll-end="true"] { --gn-list-end-fade: 16px; }
.gn-sidebar-body:focus-within { mask-image: none; }
.gn-sidebar[data-expanded="false"] .gn-sidebar-body[data-scrollable="false"] { overflow: visible; }
.gn-sidebar-brand, .gn-sidebar-search, .gn-sidebar-account, .gn-sidebar-footer { flex-shrink: 0; }
.gn-sidebar-selection {
  position: absolute;
  inset: 0 0 auto;
  height: 42px;
  opacity: 0;
  border-radius: 15px;
  pointer-events: none;
  background: color-mix(in srgb, var(--gn-selection) calc(var(--gn-strength) * 95%), transparent);
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--gn-accent) calc(var(--gn-strength) * 24%), transparent),
    inset 0 1px 2px color-mix(in srgb, var(--gn-edge-light) calc(var(--gn-strength) * 78%), transparent),
    0 6px 14px -10px color-mix(in srgb, var(--gn-accent) calc(var(--gn-strength) * 55%), transparent);
}
.gn-sidebar-group + .gn-sidebar-group {
  margin-block-start: 9px;
  padding-block-start: 9px;
  border-block-start: 1px solid var(--gn-line);
}
.gn-sidebar-group p {
  margin: 0 10px 4px;
  color: var(--gn-muted);
  font-size: .6875rem;
  font-weight: 700;
  letter-spacing: 0.03em;
  text-transform: uppercase;
}
.gn-sidebar-group ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 3px; }
.gn-sidebar-row { display: flex; align-items: center; }
.gn-sidebar-row > a,
.gn-sidebar-row > button.gn-sidebar-action,
.gn-sidebar-children a,
.gn-sidebar-account {
  display: flex;
  align-items: center;
  position: relative;
  gap: 11px;
  padding-inline: 12px;
  border: 0;
  border-radius: 14px;
  background: transparent;
  inline-size: 100%;
  min-inline-size: 0;
  text-align: left;
  transition: color 0.16s ease, background-color 0.16s ease;
}
.gn-sidebar-row > a,
.gn-sidebar-row > button.gn-sidebar-action { flex: 1; }
.gn-sidebar-icon { display: grid; place-items: center; flex: 0 0 22px; }
.gn-sidebar-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: .875rem;
  font-weight: 550;
}
.gn-sidebar [data-selected="true"] {
  font-weight: 700;
  color: color-mix(in srgb, var(--gn-accent) 92%, #064e3b);
}
.gn-sidebar [data-selected="true"][data-has-badge="false"]::after {
  content: "";
  margin-inline-start: auto;
  flex: 0 0 5px;
  block-size: 5px;
  border-radius: 50%;
  background: var(--gn-accent);
}
.gn-sidebar-disclosure[aria-expanded="false"] svg { transform: rotate(-90deg); }
.gn-sidebar-group .gn-sidebar-children {
  margin-inline-start: 18px;
  border-inline-start: 1px solid var(--gn-line);
  padding-inline-start: 5px;
}
.gn-sidebar-children a { padding-inline-start: 8px; }
.gn-sidebar-children svg { inline-size: 14px; block-size: 14px; }
.gn-sidebar-badge { inline-size: 6px; block-size: 6px; flex: none; border-radius: 50%; background: var(--gn-accent); }
.gn-sidebar-badge-slot { margin-inline-start: auto; display: inline-flex; align-items: center; gap: 4px; flex: none; }
.gn-sidebar-empty { margin: 0; padding: 10px 4px; color: var(--gn-muted); font-size: .8125rem; }
.gn-sidebar-account {
  min-block-size: 52px;
  margin-block-start: 8px;
  padding: 8px 6px 4px;
  border-block-start: 1px solid var(--gn-line);
  border-radius: 0;
}
.gn-sidebar-account[aria-current] { background: var(--gn-selection); border-radius: 12px; }
.gn-sidebar-avatar { border-radius: 50%; font-size: .72rem; font-weight: 800; }
.gn-sidebar-account > svg { margin-inline-start: auto; }
.gn-sidebar-footer {
  margin-block-start: 6px;
  padding-block-start: 8px;
  border-block-start: 1px solid color-mix(in srgb, var(--gn-line) 75%, transparent);
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.gn-sidebar-footer-btn {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 12px;
  min-block-size: 42px;
  inline-size: 100%;
  border: 0;
  border-radius: 14px;
  background: transparent;
  color: var(--gn-muted);
  font-size: .875rem;
  font-weight: 550;
  text-align: left;
  transition: background-color 0.16s ease, color 0.16s ease;
}
.gn-sidebar-footer-btn[data-active="true"] {
  background: var(--gn-selection);
  color: color-mix(in srgb, var(--gn-accent) 92%, #064e3b);
  font-weight: 700;
}
.gn-sidebar-footer-btn[data-danger="true"] {
  color: #ef4444;
}
.gn-sidebar-footer-btn[data-danger="true"]:hover {
  background: rgba(254, 226, 226, 0.72);
}
.gn-sidebar[data-expanded="false"] .gn-sidebar-footer-btn {
  justify-content: center;
  padding-inline: 0;
}
.gn-sidebar .pos-nav-pending-badge.is-collapsed {
  top: -8px;
  right: -10px;
  min-width: 18px;
  height: 18px;
  padding: 0 4px;
  font-size: 0.65rem;
}
.gn-sidebar[data-expanded="false"] :is(.gn-sidebar-row > a, .gn-sidebar-row > button.gn-sidebar-action, .gn-sidebar-account) {
  justify-content: center;
  padding-inline: 0;
}
.gn-sidebar[data-expanded="false"] [data-selected="true"][data-has-badge="false"]::after {
  position: absolute;
  inset-inline-end: 4px;
  margin-inline-start: 0;
}
.gn-sidebar[data-expanded="false"] .gn-sidebar-label {
  display: none;
  position: absolute;
  inset-inline-start: calc(100% + 10px);
  z-index: 3;
  inline-size: max-content;
  max-inline-size: 168px;
  padding: 6px 10px;
  background: var(--gn-card);
  color: var(--gn-ink);
  border: 1px solid var(--gn-line);
  border-radius: 9px;
  box-shadow: 0 8px 20px -6px color-mix(in srgb, var(--gn-shadow) 24%, transparent);
}
.gn-sidebar[data-expanded="false"][data-hover-expand="false"] :is(a, button.gn-sidebar-action):is(:hover, :focus-visible) .gn-sidebar-label {
  display: block;
}

@media (forced-colors: active) {
  .gn-sidebar a { color: LinkText; }
  .gn-sidebar [data-selected="true"], .gn-sidebar-account[aria-current] { border: 1px solid Highlight; }
  .gn-sidebar-search { border-color: CanvasText; }
}
`;

const clearNavigationGlass = {
  blur: 14,
  opacity: 0.16,
  saturation: 1.5,
  edge: 0.9,
  distortion: 22,
};

type GlassSettings = {
  blur: number;
  opacity: number;
  saturation: number;
  tint: string;
  edge: number;
  distortion: number;
};

type GlassNavItem = {
  id: string;
  label: string;
  href?: string;
  icon: ReactNode;
  /** Spoken as well as shown. For example, "2 unread messages". */
  badge?: string;
  /** Custom trailing badge rendered when expanded (e.g. numeric counter). */
  badgeContent?: ReactNode;
  /** Custom badge rendered over the icon when collapsed. */
  collapsedBadgeContent?: ReactNode;
  /** Extra accessible label override. */
  accessibleLabel?: string;
  /** Tooltip title when collapsed. */
  title?: string;
  /** Optional class name for the icon wrapper (e.g. pos-nav-icon-wrap). */
  iconWrapClassName?: string;
  /** Optional click handler for action items (e.g. modals) that do not navigate. */
  onSelect?: () => void;
};

type NavigationGlassProps = {
  /** Optional material overrides. */
  glass?: Partial<GlassSettings>;
  /** Omitting this inherits the host's scheme and semantic CSS variables. */
  theme?: "light" | "dark";
  /** A CSS color override for the selection accent. */
  accent?: string;
  /** Motion defaults to on, subject to the visitor's reduced-motion setting. */
  motion?: boolean;
  effects?: { speed?: number };
  className?: string;
  style?: CSSProperties;
};

function isPlainNavigation(event: MouseEvent<HTMLAnchorElement>) {
  return !event.defaultPrevented && event.button === 0 &&
    !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey &&
    event.currentTarget.target !== "_blank";
}

const range = (value: number | undefined, fallback: number, min: number, max: number) =>
  typeof value === "number" && Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : fallback;

const navigationSpeed = (speed?: number) => range(speed, 1, 0.5, 2);

function useNavigationReducedMotion(motion: boolean) {
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    media.addEventListener("change", update);
    update();
    return () => media.removeEventListener("change", update);
  }, []);
  return reduced || !motion;
}

const svgNamespace = "http://www.w3.org/2000/svg";

function roundedDistance(x: number, y: number, halfWidth: number, halfHeight: number, radius: number) {
  const dx = Math.abs(x) - halfWidth + radius;
  const dy = Math.abs(y) - halfHeight + radius;
  return Math.hypot(Math.max(dx, 0), Math.max(dy, 0)) + Math.min(Math.max(dx, dy), 0) - radius;
}

/**
 * Build an edge displacement map from the measured glass shape. The map is
 * regenerated after resize or a material edit. CSS blur and highlights provide
 * the material when SVG backdrop filters are unavailable.
 */
function useNavigationRefraction(scope: RefObject<HTMLDivElement | null>, distortion: number) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  useEffect(() => {
    const root = scope.current;
    const svgBackdrop = /Chrome|Chromium|Edg/.test(navigator.userAgent) && !/CriOS/.test(navigator.userAgent);
    if (!root || distortion === 0 || !svgBackdrop || !CSS.supports("backdrop-filter", "url(#lens)")) return;

    const preference = window.matchMedia("(prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active)");
    const svg = document.createElementNS(svgNamespace, "svg");
    svg.setAttribute("class", "gn-filter-defs");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.setAttribute("aria-hidden", "true");
    const definitions = document.createElementNS(svgNamespace, "defs");
    svg.append(definitions);
    root.append(svg);

    let frame = 0;
    const surfaces = Array.from(root.querySelectorAll<HTMLElement>("[data-gn-lens]"));
    const signatures = new Map<HTMLElement, string>();
    const clear = (surface: HTMLElement) => {
      surface.style.removeProperty("--gn-displacement");
      surface.style.removeProperty("--gn-lens-mask");
      signatures.delete(surface);
    };

    function build() {
      frame = 0;
      for (const [index, surface] of surfaces.entries()) {
        if (preference.matches || !surface.offsetWidth || !surface.offsetHeight) {
          clear(surface);
          continue;
        }
        const width = surface.offsetWidth;
        const height = surface.offsetHeight;
        const radius = Math.min(parseFloat(getComputedStyle(surface).borderTopLeftRadius) || 26, width / 2, height / 2);
        const signature = [width, height, radius].join(":");
        if (signatures.get(surface) === signature) continue;

        const map = document.createElement("canvas");
        map.width = Math.min(224, Math.ceil(width / 2));
        map.height = Math.min(256, Math.ceil(height / 2));
        const ctx = map.getContext("2d");
        if (!ctx) continue;
        const image = ctx.createImageData(map.width, map.height);
        const bevel = Math.min(18, height / 4);
        const distance = (x: number, y: number) =>
          roundedDistance(x - width / 2, y - height / 2, width / 2, height / 2, radius);

        for (let row = 0; row < map.height; row++) {
          for (let column = 0; column < map.width; column++) {
            const x = (column + 0.5) * width / map.width;
            const y = (row + 0.5) * height / map.height;
            const d = distance(x, y);
            const bend = d < 0 ? Math.sin(Math.min(1, -d / bevel) * Math.PI) : 0;
            const dx = distance(x + 1, y) - distance(x - 1, y);
            const dy = distance(x, y + 1) - distance(x, y - 1);
            const length = Math.hypot(dx, dy) || 1;
            const pixel = (row * map.width + column) * 4;
            image.data[pixel] = 128 + dx / length * bend * 110;
            image.data[pixel + 1] = 128 + dy / length * bend * 110;
            image.data[pixel + 2] = 128;
            image.data[pixel + 3] = 255;
          }
        }

        ctx.putImageData(image, 0, 0);
        const filterId = `gn-optics-${id}-${index}`;
        const maskId = `${filterId}-boundary`;
        const filter = document.createElementNS(svgNamespace, "filter");
        const lens = document.createElementNS(svgNamespace, "feImage");
        const displacement = document.createElementNS(svgNamespace, "feDisplacementMap");
        const attributes = (element: SVGElement, values: Record<string, string>) => {
          for (const [key, value] of Object.entries(values)) element.setAttribute(key, value);
        };
        attributes(filter, { id: filterId, x: "0", y: "0", width: "100%", height: "100%", "color-interpolation-filters": "sRGB" });
        attributes(lens, { href: map.toDataURL(), width: "100%", height: "100%", preserveAspectRatio: "none", result: "lens" });
        attributes(displacement, { in: "SourceGraphic", in2: "lens", scale: String(distortion), xChannelSelector: "R", yChannelSelector: "G" });
        filter.append(lens, displacement);
        definitions.querySelector(`#${filterId}`)?.remove();
        definitions.append(filter);

        definitions.querySelector(`#${maskId}`)?.remove();
        const bounds = document.createElementNS(svgNamespace, "mask");
        const shape = document.createElementNS(svgNamespace, "rect");
        attributes(bounds, {
          id: maskId, maskUnits: "userSpaceOnUse", maskContentUnits: "userSpaceOnUse",
          x: "0", y: "0", width: String(width), height: String(height),
        });
        attributes(shape, { width: String(width), height: String(height), rx: String(radius), fill: "white" });
        bounds.append(shape);
        definitions.append(bounds);
        surface.style.setProperty("--gn-lens-mask", `url(#${maskId})`);
        surface.style.setProperty("--gn-displacement", `url(#${filterId})`);
        signatures.set(surface, signature);
      }
    }

    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(build);
    };
    const observer = new ResizeObserver(schedule);
    surfaces.forEach(surface => observer.observe(surface));
    preference.addEventListener("change", schedule);
    root.addEventListener("glass:settled", schedule);
    schedule();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      preference.removeEventListener("change", schedule);
      root.removeEventListener("glass:settled", schedule);
      surfaces.forEach(clear);
      svg.remove();
    };
  }, [scope, id, distortion]);
}

function NavigationGlass({
  glass, theme, accent, motion = true, className = "", style, children,
}: NavigationGlassProps & { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const material = clearNavigationGlass;
  const distortion = range(glass?.distortion, material.distortion, 0, 60);
  useNavigationRefraction(root, distortion);
  const materialStyle = {
    "--gn-blur": `${range(glass?.blur, material.blur, 0, 40)}px`,
    "--gn-opacity": range(glass?.opacity, material.opacity, 0.04, 0.95),
    "--gn-saturation": range(glass?.saturation, material.saturation, 0.5, 2),
    "--gn-edge": range(glass?.edge, material.edge, 0, 1),
    "--gn-bend": distortion / 60,
    ...(glass?.tint ? { "--gn-tint": glass.tint } : {}),
    ...(accent ? { "--gn-accent": accent } : {}),
    ...style,
  } as CSSProperties;
  return (
    <div ref={root} className={`gn-scope ${className}`} data-gn-theme={theme} data-motion={motion ? "on" : "off"} style={materialStyle}>
      <style>{navigationStyles}</style>
      {children}
    </div>
  );
}

gsap.registerPlugin(Flip, useGSAP);

type GlassSidebarItem = GlassNavItem & { children?: GlassNavItem[] };
type GlassNavGroup = { label: string; items: GlassSidebarItem[] };
type ExpandableGlassSidebarProps = NavigationGlassProps & {
  groups: GlassNavGroup[];
  activeId?: string;
  brand?: string;
  brandDetail?: string;
  brandIcon?: ReactNode;
  /** An id opts the account link into active state and onNavigate. */
  account?: { id?: string; name: string; detail: string; initials: string; href?: string };
  expanded?: boolean;
  defaultExpanded?: boolean;
  /** Shows the search bar when expanded. */
  searchable?: boolean;
  /** Displays group headers when expanded. */
  showGroupLabels?: boolean;
  /** Auto-expands on mouse hover and auto-collapses on mouse leave (unless pinned). */
  autoExpandOnHover?: boolean;
  /** Delay before collapsing on mouse leave (ms). */
  collapseDelayMs?: number;
  /** Automatically collapses after clicking a navigation item. */
  collapseOnSelect?: boolean;
  /** Renders in a fixed 84px rail slot and floats the expanded panel over the workspace. */
  overlay?: boolean;
  /** Controls whether the sidebar fills its container height or uses viewport cap. */
  height?: "auto" | "full";
  /** Optional footer slot pinned below the account snippet (e.g. Settings & Logout). */
  footer?: (state: { expanded: boolean; collapse: () => void }) => ReactNode;
  selectionLight?: number;
  onExpandedChange?: (expanded: boolean) => void;
  onNavigate?: (item: GlassNavItem, event: MouseEvent<HTMLAnchorElement>) => void;
};

function LiquidGlassExpandableSidebar({
  groups,
  activeId,
  brand = "Workspace",
  brandDetail,
  brandIcon,
  account,
  expanded: controlled,
  defaultExpanded = true,
  searchable = true,
  showGroupLabels = true,
  autoExpandOnHover = false,
  collapseDelayMs = 160,
  collapseOnSelect = false,
  overlay = false,
  height = "auto",
  footer,
  onExpandedChange,
  onNavigate,
  motion = true,
  selectionLight = 1,
  effects,
  ...material
}: ExpandableGlassSidebarProps) {
  const [localExpanded, setLocalExpanded] = useState(defaultExpanded);
  const [pinned, setPinned] = useState(false);
  const [search, setSearch] = useState("");
  const [closedGroups, setClosedGroups] = useState<Set<string>>(() => new Set());
  const expanded = controlled ?? localExpanded;
  const query = searchable && expanded ? search.trim().toLowerCase() : "";

  const root = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const marker = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const toggleButton = useRef<HTMLButtonElement>(null);
  const searchBox = useRef<HTMLDivElement>(null);
  const bodyId = useId();
  const flip = useRef<ReturnType<typeof Flip.getState> | null>(null);
  const collapseTimerRef = useRef<number | null>(null);
  const suppressHoverUntilLeaveRef = useRef(false);
  const reduced = useNavigationReducedMotion(motion);
  const speed = navigationSpeed(effects?.speed);

  const clearCollapseTimer = () => {
    if (collapseTimerRef.current !== null) {
      window.clearTimeout(collapseTimerRef.current);
      collapseTimerRef.current = null;
    }
  };

  const setExpandedState = (next: boolean) => {
    if (next === expanded) return;
    if (root.current && !reduced) {
      Flip.killFlipsOf(root.current, true);
      flip.current = Flip.getState(root.current);
    }
    if (controlled === undefined) setLocalExpanded(next);
    onExpandedChange?.(next);
  };

  const collapseNow = (suppressHover = true) => {
    clearCollapseTimer();
    setPinned(false);
    if (suppressHover) suppressHoverUntilLeaveRef.current = true;
    setExpandedState(false);
  };

  const toggle = () => {
    clearCollapseTimer();
    if (expanded) {
      setPinned(false);
      suppressHoverUntilLeaveRef.current = true;
      setExpandedState(false);
    } else {
      setPinned(true);
      suppressHoverUntilLeaveRef.current = false;
      setExpandedState(true);
    }
  };

  const handlePointerEnter = (event: PointerEvent<HTMLElement>) => {
    if (!autoExpandOnHover || event.pointerType !== "mouse") return;
    clearCollapseTimer();
    if (suppressHoverUntilLeaveRef.current) return;
    setExpandedState(true);
  };

  const handlePointerLeave = (event: PointerEvent<HTMLElement>) => {
    if (!autoExpandOnHover || event.pointerType !== "mouse") return;
    suppressHoverUntilLeaveRef.current = false;
    if (pinned) return;
    clearCollapseTimer();
    collapseTimerRef.current = window.setTimeout(() => {
      setExpandedState(false);
      collapseTimerRef.current = null;
    }, collapseDelayMs);
  };

  useEffect(() => clearCollapseTimer, []);

  const filtered = groups.map(group => ({
    label: group.label,
    items: group.items.filter(item => item.label.toLowerCase().includes(query) ||
      item.children?.some(child => child.label.toLowerCase().includes(query))),
  }));
  const hasResults = filtered.some(group => group.items.length > 0);

  const clearSearch = () => {
    setSearch("");
    input.current?.focus();
  };
  const toggleGroup = (id: string) => {
    setClosedGroups(current => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };
  const navigate = (item: GlassNavItem, event: MouseEvent<HTMLAnchorElement>) => {
    if (isPlainNavigation(event)) {
      onNavigate?.(item, event);
      if (collapseOnSelect) collapseNow(true);
    }
  };
  const activateAction = (item: GlassNavItem) => {
    item.onSelect?.();
    if (collapseOnSelect) collapseNow(true);
  };

  useEffect(() => {
    if (expanded) return;
    setSearch("");
    if (searchBox.current?.contains(document.activeElement) || body.current?.contains(document.activeElement) &&
      (document.activeElement instanceof HTMLButtonElement && document.activeElement.classList.contains("gn-sidebar-disclosure") ||
        document.activeElement?.closest(".gn-sidebar-children"))) {
      toggleButton.current?.focus();
    }
  }, [expanded]);

  useGSAP(() => {
    const snapshot = flip.current;
    flip.current = null;
    if (snapshot && root.current && !reduced) {
      Flip.from(snapshot, {
        targets: root.current,
        duration: 0.36 / speed,
        ease: "power2.inOut",
        scale: false,
        onComplete: () => {
          root.current?.dispatchEvent(new CustomEvent("glass:settled", { bubbles: true }));
        },
      });
    } else if (reduced && root.current) {
      Flip.killFlipsOf(root.current, true);
    }
  }, { scope: root, dependencies: [expanded, reduced, speed] });

  const groupsSignature = groups
    .map(group => `${group.label}:${group.items.map(item => `${item.id}(${item.children?.map(child => child.id).join(",") ?? ""})`).join(",")}`)
    .join("|");

  useGSAP(context => {
    const list = body.current;
    const light = marker.current;
    if (!list || !light) return;
    let tween: gsap.core.Tween | undefined;
    const updateScrollEdges = () => {
      const remaining = list.scrollHeight - list.clientHeight;
      list.dataset.scrollable = String(remaining > 1);
      list.dataset.scrollStart = String(list.scrollTop > 1);
      list.dataset.scrollEnd = String(remaining - list.scrollTop > 1);
    };
    const update = () => {
      updateScrollEdges();
      const selected = list.querySelector<HTMLElement>('[data-selected="true"]');
      tween?.kill();
      if (!selected) {
        light.style.opacity = "0";
        return;
      }
      let top = 0;
      for (let node: HTMLElement | null = selected; node && node !== list; node = node.offsetParent as HTMLElement | null) {
        top += node.offsetTop;
      }
      const animate = !reduced && light.style.opacity === "1";
      context.ignore(() => {
        tween = gsap.to(light, { y: top, height: selected.offsetHeight, opacity: 1, duration: animate ? 0.34 / speed : 0, ease: "power2.out" });
      });
    };
    update();
    const resize = new ResizeObserver(entries => {
      if (entries.some(entry => entry.target === list)) update();
    });
    resize.observe(list);
    list.addEventListener("scroll", updateScrollEdges, { passive: true });
    return () => {
      resize.disconnect();
      list.removeEventListener("scroll", updateScrollEdges);
      tween?.kill();
    };
  }, { scope: root, dependencies: [activeId, query, expanded, closedGroups, groupsSignature, reduced, speed], revertOnUpdate: true });

  const currentAccount = account?.id !== undefined && account.id === activeId;
  const sidebarNode = (
    <NavigationGlass {...material} motion={motion}>
      <nav
        className="gn-sidebar"
        ref={root}
        data-expanded={expanded}
        data-hover-expand={autoExpandOnHover ? "true" : "false"}
        data-height={height}
        aria-label={`${brand} navigation`}
        style={{ "--gn-strength": clampEffect(selectionLight) } as CSSProperties}
        onPointerEnter={handlePointerEnter}
        onPointerLeave={handlePointerLeave}
      >
        <div className="gn-sidebar-surface gn-material" data-gn-lens="sidebar" aria-hidden="true" />
        <div className="gn-sidebar-brand">
          <span className="gn-sidebar-mark" aria-hidden="true">{brandIcon ?? <PanelsTopLeft />}</span>
          {expanded && (
            <div className="gn-sidebar-brand-copy">
              <strong>{brand}</strong>
              {brandDetail && <small>{brandDetail}</small>}
            </div>
          )}
          <button
            type="button"
            className="gn-sidebar-toggle"
            ref={toggleButton}
            aria-expanded={expanded}
            aria-controls={bodyId}
            aria-label={expanded ? "Contraer menú" : "Expandir menú"}
            title={expanded ? "Contraer menú" : "Fijar menú abierto"}
            onClick={toggle}
          >
            {expanded ? <ArrowLeftToLine aria-hidden="true" /> : <ArrowRightFromLine aria-hidden="true" />}
          </button>
        </div>

        {searchable && (
          <div className="gn-sidebar-search" hidden={!expanded} ref={searchBox}>
            <Search aria-hidden="true" />
            <input
              ref={input}
              type="search"
              aria-label="Buscar sección"
              placeholder="Buscar sección"
              value={search}
              onChange={event => setSearch(event.target.value)}
              onKeyDown={event => {
                if (event.key !== "Escape" || !search) return;
                event.preventDefault();
                event.stopPropagation();
                clearSearch();
              }}
            />
            {search && (
              <button type="button" aria-label="Limpiar búsqueda" onClick={clearSearch}>
                <X aria-hidden="true" />
              </button>
            )}
          </div>
        )}

        <div className="gn-sidebar-body" ref={body} id={bodyId}>
          <div className="gn-sidebar-selection" ref={marker} aria-hidden="true" />
          {filtered.filter(group => group.items.length > 0).map(group => (
            <div className="gn-sidebar-group" key={group.label}>
              {expanded && showGroupLabels && <p>{group.label}</p>}
              <ul aria-label={group.label}>
                {group.items.map(item => {
                  const children = item.label.toLowerCase().includes(query) ? item.children :
                    item.children?.filter(child => child.label.toLowerCase().includes(query));
                  const open = expanded && (!!query || !closedGroups.has(item.id));
                  const childIsCurrent = item.children?.some(child => child.id === activeId);
                  const current = item.id === activeId;
                  const currentBranch = childIsCurrent && !open;
                  const panelId = `${bodyId}-${encodeURIComponent(item.id)}`;
                  const hasCustomBadge = Boolean(item.badgeContent || item.collapsedBadgeContent || item.badge);
                  const ariaLabel = item.accessibleLabel ?? (item.badge ? `${item.label}, ${item.badge}` : item.label);
                  const itemInner = (
                    <>
                      <span className={`gn-sidebar-icon ${item.iconWrapClassName ?? ""}`.trim()} aria-hidden="true">
                        {item.icon}
                        {!expanded && item.collapsedBadgeContent}
                      </span>
                      <span className="gn-sidebar-label" aria-hidden="true">{item.label}</span>
                      {expanded && item.badgeContent ? (
                        <span className="gn-sidebar-badge-slot" aria-hidden="true">{item.badgeContent}</span>
                      ) : expanded && item.badge ? (
                        <span className="gn-sidebar-badge" aria-hidden="true" />
                      ) : null}
                    </>
                  );

                  return (
                    <li key={item.id}>
                      <div className="gn-sidebar-row">
                        {item.onSelect || !item.href ? (
                          <button
                            type="button"
                            className="gn-sidebar-action"
                            data-selected={current || !!currentBranch}
                            data-has-badge={hasCustomBadge ? "true" : "false"}
                            aria-label={ariaLabel}
                            aria-current={current ? "page" : currentBranch ? "location" : undefined}
                            title={!expanded ? (item.title ?? ariaLabel) : undefined}
                            onClick={() => activateAction(item)}
                          >
                            {itemInner}
                          </button>
                        ) : (
                          <a
                            href={item.href}
                            data-selected={current || !!currentBranch}
                            data-has-badge={hasCustomBadge ? "true" : "false"}
                            aria-label={ariaLabel}
                            aria-current={current ? "page" : currentBranch ? "location" : undefined}
                            title={!expanded ? (item.title ?? ariaLabel) : undefined}
                            onClick={event => navigate(item, event)}
                          >
                            {itemInner}
                          </a>
                        )}
                        {expanded && !!children?.length && !query && (
                          <button
                            type="button"
                            className="gn-sidebar-disclosure"
                            aria-label={`${item.label} subsecciones`}
                            aria-expanded={open}
                            aria-controls={panelId}
                            onClick={() => toggleGroup(item.id)}
                          >
                            <ChevronDown aria-hidden="true" />
                          </button>
                        )}
                      </div>
                      {!!children?.length && (
                        <ul className="gn-sidebar-children" id={panelId} hidden={!open}>
                          {children.map(child => (
                            <li key={child.id}>
                              <a
                                href={child.href ?? "#"}
                                aria-current={child.id === activeId ? "page" : undefined}
                                data-selected={child.id === activeId}
                                data-has-badge={Boolean(child.badgeContent || child.badge) ? "true" : "false"}
                                onClick={event => navigate(child, event)}
                              >
                                <span className="gn-sidebar-icon" aria-hidden="true">{child.icon}</span>
                                <span className="gn-sidebar-label">{child.label}</span>
                              </a>
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
          <p role="status" className={hasResults ? "gn-sr-only" : "gn-sidebar-empty"}>
            {!hasResults && (query ? "Sin resultados. Intenta otro nombre." : "Sin secciones disponibles.")}
            {hasResults && query && "Secciones coincidentes mostradas."}
          </p>
        </div>

        {account && (
          account.href ? (
            <a
              className="gn-sidebar-account"
              href={account.href}
              aria-label={expanded ? undefined : account.name}
              aria-current={currentAccount ? "page" : undefined}
              onClick={event => {
                if (account.id) navigate({ id: account.id, label: account.name, href: account.href, icon: null }, event);
              }}
            >
              <span className="gn-sidebar-avatar" aria-hidden="true">{account.initials}</span>
              <span className="gn-sidebar-label" aria-hidden={!expanded || undefined}>
                <strong>{account.name}</strong>{" "}<small>{account.detail}</small>
              </span>
              {expanded && <ChevronRight aria-hidden="true" />}
            </a>
          ) : (
            <div className="gn-sidebar-account" aria-label={expanded ? undefined : `${account.name} · ${account.detail}`}>
              <span className="gn-sidebar-avatar" aria-hidden="true">{account.initials}</span>
              {expanded && (
                <span className="gn-sidebar-label">
                  <strong>{account.name}</strong>
                  <small>{account.detail}</small>
                </span>
              )}
            </div>
          )
        )}

        {footer && (
          <div className="gn-sidebar-footer">
            {footer({ expanded, collapse: () => collapseNow(true) })}
          </div>
        )}
      </nav>
    </NavigationGlass>
  );

  if (overlay) {
    return <div className="gn-sidebar-slot pos-sidebar">{sidebarNode}</div>;
  }
  return sidebarNode;
}

const clampEffect = (value = 1) => Number.isFinite(value) ? Math.max(0, Math.min(1.5, value)) : 1;

export default LiquidGlassExpandableSidebar;
export { LiquidGlassExpandableSidebar };
export type {
  ExpandableGlassSidebarProps,
  GlassNavItem,
  NavigationGlassProps,
  GlassSettings,
  GlassNavGroup,
  GlassSidebarItem,
};

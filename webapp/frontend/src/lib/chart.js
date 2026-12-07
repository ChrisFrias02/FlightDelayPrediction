// Settings shared by every chart.
import { C } from "./colors.js";

// The model calls a flight "late" when its risk score is at least 40%.
export const THRESHOLD = 0.4;

// Quiet axes: no tick marks or axis lines, small grey labels.
export const axis = { tickLine: false, axisLine: false, tick: { fontSize: 11.5, fill: C.ink3 } };

// Light grey highlight behind the hovered bar.
export const hoverCursor = { fill: "#f2f5f6" };

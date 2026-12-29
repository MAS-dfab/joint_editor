/** What the panels show, and how they talk to the bridge (`joint_editor.server`). */
import { reactive } from "vue";

/** A field of a kind of step, as Python's STEP_KINDS. */
export interface FieldSpec {
  key: string;
  label: string;
  /** What it is called in the code */
  name: string;
  type: "name" | "role" | "side" | "plane" | "point" | "pivot" | "place" | "direction" | "axis" | "expression" | "bool" | "choice" | "tag" | "tenon" | "roles";
  /** The group the field is shown in: "Apply on", "Where", "Size", ... */
  section: string;
  unit: string;
  help: string;
  /** For a choice: [value, label] */
  options: [string, string][];
  /** The fields it stands in for, where a joint uses it; else it isn't shown */
  instead_of: string[];
  /** The field it goes with: shown where that one is used */
  only_with: string;
  /** The step finds it from its other fields where it is empty */
  found: boolean;
}

export interface StepKind {
  label: string;
  help: string;
  /** "geometry", "measure", "beams" or "processing" */
  category: string;
  /** What the step makes for later steps: "plane", "point", "number", or null */
  makes: string | null;
  /** The names of its two processings, where it is one in each beam: two nodes that share their parameters */
  parts: string[];
  /** The kind of processing it goes with, for one that fits another: a tenon, for a mortise */
  fits: string;
  fields: FieldSpec[];
}

export interface Step {
  id: string;
  kind: string;
  label: string;
  condition: string;
  suppressed: boolean;
  fields: Record<string, string | boolean | string[]>;
}

export interface Parameter {
  name: string;
  expression: string;
  kind: string;
  exposed: boolean;
  description: string;
  /** Its range, for the slider and the joint's check: a number, or "" for none */
  min: string;
  max: string;
}

/** A measured distance, drawn as a dimension: its ends in viewer units. */
export interface Dimension {
  id: string;
  a: number[];
  b: number[];
  text: string;
  selected: boolean;
}

export interface Design {
  version: number;
  name: string;
  description: string;
  topology: string;
  roles: string[];
  /** For each role, the role of the beam its reference side faces */
  beams: { faces: string }[];
  parameters: Parameter[];
  steps: Step[];
}

/** "ok", "error", "inactive" (its condition was false), "not_reached" (after an error), "skipped" */
export type Status = "ok" | "error" | "inactive" | "not_reached" | "skipped";

/** One of the Fixtures the joint is tried against (ADR-0019). */
export interface FixtureRow {
  id: string;
  name: string;
  /** In the module's own Fixture file, and so one that can be changed */
  own: boolean;
  status: "ok" | "error" | "pending";
  message: string | null;
}

/** The Fixture the joint is drawn on, as its form shows it. */
export interface FixtureForm {
  id: string;
  name: string;
  own: boolean;
  /** How its first two beams meet, in degrees; none if they don't */
  angle: number | null;
  slope: number | null;
  beams: { role: string; width: number; height: number }[];
}

/** What the bridge sends after each Run and each action (`timeline` in joint_editor.server). */
export interface BridgeState {
  /** A timeline, one changed by hand since, or code that never had one (ADR-0020) */
  mode: "timeline" | "locked" | "code";
  /** Switched to code: worked on as code, timeline or not (ADR-0022) */
  asCode: boolean;
  module: string | null;
  design: Design | null;
  /** How its beams meet, also where it was edited by hand and there is no design to show */
  topology: string | null;
  selected: string | null;
  /** Which of its two processings, where the selected step is one in each beam */
  part: number;
  /** The card the timeline is shown up to ("start" is before the first), or null: all of it */
  at: string | null;
  /** The role of the beam clicked in the view: the one a new step is for */
  beam: string | null;
  canUndo: boolean;
  canRedo: boolean;
  view: Omit<DesignerState, "design" | "selected" | "part" | "at" | "beam" | "canUndo" | "canRedo"> | null;
  fixtures: { list: FixtureRow[]; chosen: string | null; form: FixtureForm | null };
  library: Existing[];
}

/** One number, switch or choice of an existing joint. */
export interface Setting {
  name: string;
  label: string;
  help: string;
  kind: "length" | "angle" | "number" | "bool" | "choice" | "profile";
  min: number | null;
  max: number | null;
  default: number | boolean | string | null;
  options: string[];
  value: number | boolean | string | [number, number][] | null;
  /** Set here; else the joint works it out from the beams */
  given: boolean;
}

export interface Base {
  joint: string;
  title: string;
  help: string;
  /** What the beams have to be like, where it can't be made on all */
  needs: string;
  settings: Setting[];
  processings: { id: string; beam: string; kind: string; label: string }[];
  error: string | null;
}

/**
 * What is before a processing in the timeline: the planes it is made from (those a step makes have a card already),
 * or a step of an existing joint that can be opened, such as a longer beam.
 */
export interface PlanesCard {
  id: string;
  /** The processing it stands before: "base:0", or a step's "s3:0" */
  before: string;
  /** Its icon: "plane", or the kind of the step */
  kind: string;
  title: string;
  label: string;
  beam: string | null;
  uses: string[];
  /** What it does, in a sentence; "" for planes that are only used */
  about: string;
}

/** An existing joint in the list. */
export interface Existing {
  joint: string;
  title: string;
  topology: string;
  help: string;
}

/** The open file, as VS Code has it (extension/src/joints.ts). */
export interface OpenFile {
  looking: boolean;
  path: string | null;
  mine: { path: string; name: string; topology: string }[];
}

/** What the timeline's panels draw: the design, and what it came to on the Fixture. */
export interface DesignerState {
  design: Design;
  selected: string | null;
  part: number;
  at: string | null;
  beam: string | null;
  canUndo: boolean;
  canRedo: boolean;
  status: Record<string, Status>;
  errors: Record<string, string>;
  values: Record<string, string>;
  /** The worked-out value of each expression field of each step: step id -> field -> value */
  stepValues: Record<string, Record<string, string>>;
  /** What the measure steps came to: step id -> value */
  results: Record<string, string>;
  /** Where the point steps are: step id -> "x, y, z" */
  points: Record<string, string>;
  error: string | null;
  topology: string | null;
  topologyWarning: string | null;
  /** What each step uses by name: parameters, measurements, earlier planes and points */
  uses: Record<string, string[]>;
  /** What each step's reference fields may name: [value, label, type] */
  references: Record<string, [string, string, string][]>;
  /** The measured distances, as dimensions in the view (none while their layer is hidden) */
  dimensions: Dimension[];
  /** The selected step's BTLx processings: their values, as a carpenter reads them */
  machining: { beam: string; kind: string; label: string; cuts: boolean; values: [string, string, string][] }[];
  /** The planes of the selected lap, where it goes down to a floor: what each does, and [value, name] of each.
   * Or the place and sizes of a mortise or notch that fits something */
  box: { what: string; planes: [string, string][]; note: string }[];
  /** The beam that lap is with, and which side of its plane it takes: "along" its normal or "opposite" */
  lap: { other: string; way: string } | null;
  /** What the selected mortise or notch fits, by name ("": it is on its own), and what each of its fields comes to */
  fits: { with: string; values: Record<string, string> } | null;
  /** The joint of compas_timber this one starts from, if it does */
  base: Base | null;
  planes: PlanesCard[];
  /** The planes each processing is made from, by name: "base:0" or "s3:0" -> "butt plane" */
  madeFrom: Record<string, string>;
  vocabulary: {
    stepKinds: Record<string, StepKind>;
    parameterKinds: Record<string, string>;
    sides: Record<string, string>;
    categories: Record<string, { label: string; help: string }>;
    /** The order of the dicts' keys, which the trip from Python doesn't keep */
    order: { categories: string[]; stepKinds: string[]; topologies: string[]; sides: string[] };
    topologies: Record<string, string>;
    measurements: Record<string, string>;
    functions: Record<string, string>;
  };
}

/** A field being picked in the view (see picking.ts). */
export interface Picking {
  stepId: string;
  field: string;
  /** The field's type: plane, point, ..., or "side" (a long side of `beam`) */
  type: string;
  beam?: string;
  /** What is under the pointer, as Python names it */
  label: string;
}

/** Everything as the bridge last sent it, and what only this page knows. */
export const designer = reactive<{
  bridge: BridgeState | null;
  /** The timeline's half of it, while the module is one */
  state: DesignerState | null;
  /** Counts the states received: fields put back Python's value after each one. */
  version: number;
  /** The field being picked in the view, if one is */
  picking: Picking | null;
  /** Why the last action was not done, in words */
  notice: string | null;
  /** The `jointEditor.codeMode` setting: whether the no-code / code switch is offered */
  codeMode: boolean;
  file: OpenFile;
}>({ bridge: null, state: null, version: 0, picking: null, notice: null, codeMode: false, file: { looking: false, path: null, mine: [] } });

/** Takes a state from the bridge, or forgets the last one. */
export function receive(next: BridgeState | null): void {
  designer.bridge = next;
  const { design = null, view = null } = next ?? {};
  designer.state =
    next && design && view
      ? { ...view, design, selected: next.selected, part: next.part, at: next.at, beam: next.beam, canUndo: next.canUndo, canRedo: next.canRedo }
      : null;
  designer.version += 1;
}

/** The colours of the beams in the view, by role (as Python's display.BEAM_COLORS). */
const BEAM_COLORS = ["#f3cf72", "#86bbe6", "#9fcf8a", "#d9a0c8", "#c9a37e", "#8fd0c9"];

export function roleColor(role: string): string {
  const index = designer.state?.design.roles.indexOf(role) ?? -1;
  return index < 0 ? "#999" : BEAM_COLORS[index % BEAM_COLORS.length];
}

/** What a side that swaps says when it is pointed at, in a joint of more than two beams. */
export const SWAPS = ": it can change places with the one opposite where a corner is mirrored. Ref or opp to the other beam can't";

/** The other beams a side of `role` can be relative to; none to choose where there are two. */
export function others(role: string): string[] {
  const roles = designer.state?.design.roles ?? [];
  return roles.length > 2 && roles.includes(role) ? roles.filter((one) => one !== role) : [];
}

function faced(role: string): string {
  const design = designer.state?.design;
  return design?.beams[design.roles.indexOf(role)]?.faces ?? "";
}

/** A side of `role`, and the beam it is relative to: "ref>post", or "ref" where that is the beam it faces. */
export function sideAndBeam(role: string, key: string): { side: string; to: string } {
  const [side, to] = key.split(">");
  return { side, to: to ?? faced(role) };
}

/** The other way: how a side of `role` relative to `to` is written. */
export function sideKey(role: string, side: string, to: string): string {
  return !to || to === faced(role) ? side : `${side}>${to}`;
}

/** Highlights a beam's side or a plane (as a plane field's value) in the view; null clears it. */
export function hover(ref: string | null): void {
  void send("hover", { ref });
}

/** The page's line to the bridge (viewer.ts); absent where the viewport is in a browser. */
interface Host {
  request(cmd: string, body: unknown): Promise<unknown>;
}
interface Answer {
  notice: string | null;
  pick: { ref: string | null; label: string } | null;
  /** To `offers`: every kind of step, and why it can't start on the beam, or "" */
  offers?: Record<string, string>;
}

/** Actions nobody pressed a button for: they neither raise a notice nor clear one. */
const QUIET = new Set(["ready", "hover", "pick_hover", "beam", "offers"]);

/** Sends an action to the bridge; what it changes comes back as a state. */
export async function send(action: string, data?: unknown): Promise<Answer | null> {
  const host = (window as { jointEditorHost?: Host }).jointEditorHost;
  if (!host) return null;
  try {
    const answer = (await host.request("timeline", { action, data: data ?? {} })) as Answer;
    if (!QUIET.has(action)) designer.notice = answer.notice;
    return answer;
  } catch (error) {
    if (!QUIET.has(action)) designer.notice = error instanceof Error ? error.message : String(error);
    return null;
  }
}

/** Asks VS Code for another joint: an existing one, one's own, or a new one. */
export async function ask(action: "look" | "scratch" | "own" | "open" | "profiles", value?: string): Promise<unknown> {
  const host = (window as { jointEditorHost?: Host }).jointEditorHost;
  try {
    return await host?.request("joint", { action, value });
  } catch (error) {
    designer.notice = error instanceof Error ? error.message : String(error);
    return null;
  }
}

/** A profile drawn in Rhino, from the sections.json it was written to. */
export interface Profile {
  name: string;
  points: [number, number][];
}

/** The selected step, if any. */
export function selectedStep(): Step | null {
  const state = designer.state;
  if (!state?.selected) return null;
  return state.design.steps.find((step) => step.id === state.selected) ?? null;
}

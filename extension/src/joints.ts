/**
 * Opening joints from the page itself: an existing one to look at, one's own, or a new one.
 *
 * A joint is always a file, since that is what a Run is of. One that is only looked at is written in the
 * extension's own storage, and starting from it copies that file, with the numbers as they are then, to
 * where the person says. The files are opened without a tab: the page is the way of working, the code is
 * there for who opens it.
 */
import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { Logger } from "./log";

/** One's own joint, as the page lists it. */
interface Own {
  path: string;
  name: string;
  /** How its beams meet: "L", "T" or "X". */
  topology: string;
}

/** A closed shape drawn in Rhino. */
interface Profile {
  name: string;
  points: [number, number][];
}

/** What the page knows about the open file besides what the bridge says. */
export interface OpenJoint {
  /** An existing joint that is only looked at: it can't be added to. */
  looking: boolean;
  path: string | null;
  mine: Own[];
}

interface Editor {
  /** `joint-editor new` with these arguments; answers the module's path, or undefined once it said why not. */
  create(target: vscode.Uri, args: string[]): Promise<vscode.Uri | undefined>;
  /** Asks where a new joint goes. */
  askWhere(title: string): Promise<vscode.Uri | undefined>;
  /** Runs the module and shows it in the page. */
  show(uri: vscode.Uri): Promise<void>;
  /** The page is to be told again what is open. */
  changed(): void;
}

const LAST = "jointEditor.last";
const FIRST = "TTenonMortiseJoint";
const TOPOLOGIES = ["L", "T", "X"];

export class Joints {
  private readonly storage: vscode.Uri;
  private current: string | null = null;
  private mine: Own[] = [];

  constructor(
    private readonly context: vscode.ExtensionContext,
    private readonly editor: Editor,
    private readonly log: Logger,
  ) {
    this.storage = vscode.Uri.joinPath(context.globalStorageUri, "looking");
    this.clean();
  }

  /** Drops the looks of days ago; another window may have today's open. */
  private clean(): void {
    try {
      for (const name of fs.readdirSync(this.storage.fsPath)) {
        if (Date.now() - Number(name) > 2 * 24 * 3600 * 1000) {
          fs.rmSync(path.join(this.storage.fsPath, name), { recursive: true, force: true });
        }
      }
    } catch {
      // none yet
    }
  }

  /** Whether `uri` is a joint that is only looked at. */
  isLooking(uri: vscode.Uri): boolean {
    return !path.relative(this.storage.fsPath, uri.fsPath).startsWith("..");
  }

  /** The joint now shown. */
  opened(uri: vscode.Uri): void {
    this.current = uri.fsPath;
    void this.context.workspaceState.update(LAST, this.isLooking(uri) ? undefined : uri.fsPath);
    void this.list();
  }

  state(): OpenJoint {
    const looking = this.current !== null && this.isLooking(vscode.Uri.file(this.current));
    return { looking, path: looking ? null : this.current, mine: this.mine };
  }

  /** What the page asks for. */
  async handle(body: Record<string, unknown>): Promise<unknown> {
    const { action, value } = body as { action?: string; value?: string };
    if (action === "look" && value) {
      await this.look(value);
    } else if (action === "scratch" && value && TOPOLOGIES.includes(value)) {
      await this.start(["--timeline", `scratch:${value}`], "New joint from two beams");
    } else if (action === "own" && this.current) {
      await this.start(["--like", this.current], "Start your own joint from this one");
    } else if (action === "open" && value && this.mine.some((one) => one.path === value)) {
      await this.open(vscode.Uri.file(value));
    } else if (action === "profiles") {
      return this.profiles();
    }
    return null;
  }

  /** The profiles in a sections.json the person chooses, as Anja's script in Rhino writes them; null if none was chosen. */
  private async profiles(): Promise<Profile[] | null> {
    const [file] =
      (await vscode.window.showOpenDialog({
        title: "Load a profile",
        openLabel: "Load",
        filters: { "Profiles from Rhino": ["json"] },
        defaultUri: this.current && !this.isLooking(vscode.Uri.file(this.current)) ? vscode.Uri.file(path.dirname(this.current)) : undefined,
      })) ?? [];
    if (!file) {
      return null;
    }
    let sections: Profile[] = [];
    try {
      sections = JSON.parse(await fs.promises.readFile(file.fsPath, "utf8")).sections ?? [];
    } catch (error) {
      this.log.info(`${file.fsPath} can't be read: ${(error as Error).message}`);
    }
    if (!sections.length) {
      throw new Error(`There are no profiles in ${path.basename(file.fsPath)}. It has to be a sections.json written from Rhino.`);
    }
    return sections.map(({ name, points }) => ({ name, points }));
  }

  /** Opens the joint worked on last, or an existing one to look at. */
  async resume(): Promise<void> {
    const last = this.context.workspaceState.get<string>(LAST);
    if (last && fs.existsSync(last)) {
      await this.open(vscode.Uri.file(last));
    } else {
      await this.look(FIRST);
    }
  }

  /** An existing joint, as it is: written anew each time, in a folder of its own, so nothing is left of the last look. */
  private async look(joint: string): Promise<void> {
    if (!/^[A-Za-z]+$/.test(joint)) {
      return;
    }
    const target = vscode.Uri.joinPath(this.storage, String(Date.now()), `look_at_${joint}.py`);
    fs.mkdirSync(path.dirname(target.fsPath), { recursive: true });
    const made = await this.editor.create(target, ["--timeline", `existing:${joint}`]);
    if (made) {
      await this.open(made);
    }
  }

  private async start(args: string[], title: string): Promise<void> {
    const target = await this.editor.askWhere(title);
    const made = target && (await this.editor.create(target, args));
    if (made) {
      await this.open(made);
    }
  }

  private async open(uri: vscode.Uri): Promise<void> {
    await this.editor.show(uri);
  }

  /** The joints with a timeline in the open folder. */
  private async list(): Promise<void> {
    const found = await vscode.workspace.findFiles("**/*.fixture.json", "**/{node_modules,.venv}/**", 200);
    const mine: Own[] = [];
    for (const file of found) {
      try {
        const module = file.fsPath.replace(/\.fixture\.json$/, ".py");
        const design = JSON.parse(await fs.promises.readFile(file.fsPath, "utf8")).timeline;
        if (design?.name && fs.existsSync(module)) {
          mine.push({ path: module, name: design.name, topology: design.topology });
        }
      } catch (error) {
        this.log.debug(`${file.fsPath} is no joint: ${(error as Error).message}`);
      }
    }
    this.mine = mine.sort((a, b) => a.name.localeCompare(b.name));
    this.editor.changed();
  }
}

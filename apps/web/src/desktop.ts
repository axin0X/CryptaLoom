export interface DesktopBridge {
  readonly apiBaseUrl?: string;
  readonly platform?: string;
  readonly versions?: {
    readonly electron?: string;
    readonly chrome?: string;
    readonly node?: string;
  };
  readonly chooseDirectory?: () => Promise<string | null>;
  readonly quit?: () => Promise<boolean>;
  readonly runtimeInfo?: () => Promise<{
    readonly appVersion: string;
    readonly backendOwned: boolean;
    readonly port: number;
  }>;
  readonly showAbout?: () => Promise<boolean>;
  readonly openHelp?: () => Promise<boolean>;
  readonly checkUpdates?: () => Promise<boolean>;
}

export function getDesktopBridge(): DesktopBridge | undefined {
  return (window as Window & { cryptaloomDesktop?: DesktopBridge }).cryptaloomDesktop;
}

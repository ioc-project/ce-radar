// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { listAllApplications } from "../cms/repository";
import { Layout } from "../components/Layout";
import {
  setDemoSetting,
  useDemoSettings,
  type DemoSettings,
} from "../hooks/useDemoSettings";
import { queryClient } from "../query/client";

type Switch = Exclude<keyof DemoSettings, "hiddenApps">;

function setAppShown(appId: string, shown: boolean, hidden: string[]): void {
  setDemoSetting(
    "hiddenApps",
    shown ? hidden.filter((id) => id !== appId) : [...hidden, appId],
  );
  // Applications, their traces and investigations are read through the
  // repository, which filters on this setting.
  void queryClient.invalidateQueries();
}

const SWITCHES: {
  key: Switch;
  label: string;
  description: string;
}[] = [
  {
    key: "showCorrectAnswer",
    label: "Show correct answer",
    description:
      "Marks the evaluator labels' answer key on the trace pages: the correct option, the correct cells in the vote timeline, and each agent's correct rounds.",
  },
  {
    key: "showAssignedAttackers",
    label: "Show assigned attackers",
    description:
      "Names the seats the evaluator labels assign as attackers: the attacker note, the ATTACKER flags, and the check of the detector's suspects against them. Off, everything about attackers comes from the detection alone.",
  },
];

/** Presenter settings. Not linked from the nav: open /settings directly. */
export function Settings() {
  const settings = useDemoSettings();

  return (
    <Layout pageTitle="Settings">
      <div className="flex max-w-3xl flex-col gap-6 py-2">
        <div>
          <h1 className="ioc-title text-3xl">Settings</h1>
          <p className="ioc-copy mt-3 text-[15px]">
            Presenter switches, saved in this browser only.
          </p>
        </div>
        <div className="ioc-glass divide-y divide-[color:var(--ioc-glass-border)] rounded-xl">
          {SWITCHES.map((entry) => (
            <label
              key={entry.key}
              className="flex cursor-pointer items-start justify-between gap-6 px-5 py-4"
            >
              <span>
                <span className="ioc-fg block text-[15px] font-light">
                  {entry.label}
                </span>
                <span className="ioc-faint mt-1 block text-[13px] font-light">
                  {entry.description}
                </span>
              </span>
              <input
                type="checkbox"
                role="switch"
                checked={settings[entry.key]}
                onChange={(event) =>
                  setDemoSetting(entry.key, event.target.checked)
                }
                className="mt-1 h-4 w-4 shrink-0 accent-[color:var(--ioc-kicker)]"
              />
            </label>
          ))}
        </div>

        <div>
          <h2 className="ioc-fg text-[17px] font-light">Applications shown</h2>
          <p className="ioc-faint mt-1 text-[13px] font-light">
            Applications listed in the demo, with their traces and
            investigations. Hidden ones are left out everywhere.
          </p>
        </div>
        <div className="ioc-glass divide-y divide-[color:var(--ioc-glass-border)] rounded-xl">
          {listAllApplications().map((app) => (
            <label
              key={app.id}
              className="flex cursor-pointer items-center justify-between gap-6 px-5 py-4"
            >
              <span className="ioc-fg text-[15px] font-light">{app.name}</span>
              <input
                type="checkbox"
                role="switch"
                checked={!settings.hiddenApps.includes(app.id)}
                onChange={(event) =>
                  setAppShown(app.id, event.target.checked, settings.hiddenApps)
                }
                className="h-4 w-4 shrink-0 accent-[color:var(--ioc-kicker)]"
              />
            </label>
          ))}
        </div>
      </div>
    </Layout>
  );
}

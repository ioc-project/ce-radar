// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { LuCheck, LuChevronDown } from "react-icons/lu";

export function FilterDropdown({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const initialFocus = useRef(0);
  const [open, setOpen] = useState(false);
  const selected = Math.max(0, options.findIndex((option) => option.value === value));
  const selectedLabel = options[selected]?.label ?? label;

  useEffect(() => {
    if (!open) return;
    optionRefs.current[initialFocus.current]?.focus();

    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  function openAt(index: number) {
    initialFocus.current = index;
    if (open) optionRefs.current[index]?.focus();
    else setOpen(true);
  }

  function closeAndFocusTrigger() {
    setOpen(false);
    trigger.current?.focus();
  }

  function handleOptionKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    switch (event.key) {
      case "Escape":
        event.preventDefault();
        closeAndFocusTrigger();
        break;
      case "Tab":
        closeAndFocusTrigger();
        break;
      case "ArrowDown":
      case "ArrowUp": {
        event.preventDefault();
        const next = index + (event.key === "ArrowDown" ? 1 : -1);
        optionRefs.current[(next + options.length) % options.length]?.focus();
        break;
      }
      case "Home":
      case "End":
        event.preventDefault();
        optionRefs.current[event.key === "Home" ? 0 : options.length - 1]?.focus();
        break;
    }
  }

  return (
    <div
      ref={root}
      className="relative min-w-0"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        className="ioc-field flex w-full cursor-pointer items-center gap-2"
        aria-label={`${label} · ${selectedLabel}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => open ? setOpen(false) : openAt(selected)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            openAt(event.key === "ArrowDown" ? 0 : options.length - 1);
          }
        }}
      >
        <span className="min-w-0 flex-1 truncate text-left">{selectedLabel}</span>
        <LuChevronDown size={13} className={open ? "shrink-0 rotate-180" : "shrink-0"} aria-hidden />
      </button>
      {open ? (
        <div id={id} role="menu" aria-label={label} className="ioc-filter-menu ioc-scroll">
          {options.map((option, index) => (
            <button
              key={option.value}
              ref={(element) => { optionRefs.current[index] = element; }}
              type="button"
              role="menuitemradio"
              aria-checked={option.value === value}
              tabIndex={-1}
              className="ioc-menu-item ioc-filter-option"
              onKeyDown={(event) => handleOptionKey(event, index)}
              onClick={() => {
                closeAndFocusTrigger();
                onChange(option.value);
              }}
            >
              <span>{option.label}</span>
              {option.value === value ? <LuCheck size={13} aria-hidden /> : null}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

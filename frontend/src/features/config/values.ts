/**
 * Conversion between a configuration and the text of its fields. An empty field is not a value:
 * it means « inherited », and is never sent to the server.
 */
import { ApiError } from "../../api/client";
import { durationInput, formatDuration, formatNumber } from "../../app/format";
import type { FieldDef } from "./fields";

export type Config = Record<string, unknown>;
export type FieldValues = Record<string, string>;

const isObject = (value: unknown): value is Config =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export function getPath(config: unknown, path: string): unknown {
  return path
    .split(".")
    .reduce<unknown>((current, key) => (isObject(current) ? current[key] : undefined), config);
}

function setPath(config: Config, path: string, value: unknown): void {
  const keys = path.split(".");
  const last = keys.pop();
  if (last === undefined) return;
  let current = config;
  for (const key of keys) {
    if (!isObject(current[key])) current[key] = {};
    current = current[key] as Config;
  }
  current[last] = value;
}

/** Remove a value, then the objects it leaves empty. */
function removePath(config: Config, path: string): void {
  const keys = path.split(".");
  const last = keys.pop() ?? "";
  const parent = keys.length ? getPath(config, keys.join(".")) : config;
  if (!isObject(parent)) return;
  Reflect.deleteProperty(parent, last);
  if (keys.length && Object.keys(parent).length === 0) removePath(config, keys.join("."));
}

/** A setting is a word, a number or a switch; anything else is shown as JSON. */
function word(value: unknown): string {
  return typeof value === "string" || typeof value === "boolean" || typeof value === "number"
    ? String(value)
    : JSON.stringify(value);
}

export function toText(field: FieldDef, value: unknown): string {
  if (value === undefined || value === null) return "";
  if (Array.isArray(value)) return value.join(field.kind === "list" ? "\n" : ", ");
  if (typeof value === "number") {
    if (field.kind === "duration") return durationInput(value);
    if (field.kind === "ratio") return String(Math.round(value * 10_000) / 100).replace(".", ",");
    return String(value).replace(".", ",");
  }
  return word(value);
}

/** Value as it is read, with its unit. */
export function toDisplay(field: FieldDef, value: unknown): string {
  if (value === undefined || value === null || (Array.isArray(value) && value.length === 0)) {
    return field.path.endsWith("accepted_statuses") ? "2xx" : "aucun";
  }
  if (typeof value === "boolean") return value ? "oui" : "non";
  if (field.kind === "choice") {
    return field.options?.find((option) => option.value === value)?.label ?? word(value);
  }
  if (typeof value === "number") {
    if (field.kind === "duration") return formatDuration(value);
    const number = formatNumber(field.kind === "ratio" ? value * 100 : value);
    return field.unit ? `${number} ${field.unit}` : number;
  }
  return Array.isArray(value) ? value.join(", ") : word(value);
}

export function readValues(fields: FieldDef[], config: unknown): FieldValues {
  return Object.fromEntries(
    fields.map((field) => [field.path, toText(field, getPath(config, field.path))]),
  );
}

const NUMBER = /^-?\d+([.,]\d+)?$/;

function parse(field: FieldDef, text: string): unknown {
  const value = text.trim();
  switch (field.kind) {
    case "boolean":
      return value === "true";
    case "integer":
    case "decimal":
    case "ratio": {
      const compact = value.replace(/\s/g, "");
      if (!NUMBER.test(compact)) throw new Error("un nombre est attendu");
      const number = Number(compact.replace(",", "."));
      return field.kind === "ratio" ? number / 100 : number;
    }
    case "integers":
      return value.split(/[\s,;]+/).map((item) => {
        if (!/^\d+$/.test(item))
          throw new Error("des nombres séparés par des virgules sont attendus");
        return Number(item);
      });
    case "list":
      return value
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
    case "duration":
      if (/^\d+$/.test(value)) return Number(value);
      if (!/^\d+\s*(s|min|m|h|d|j)$/i.test(value)) {
        throw new Error("une durée est attendue, par exemple 30s, 5min, 1h ou 2j");
      }
      return value.replace(/\s/g, "");
    case "choice":
      return text; // a tabulation is a legitimate choice
    case "text":
      return value;
  }
}

/**
 * Configuration to send: the known one, changed by the fields. Parameters that the form does not
 * show, written by hand in a file for example, are kept.
 */
export function buildConfig(base: Config, fields: FieldDef[], values: FieldValues) {
  const config = structuredClone(base);
  const errors: FieldValues = {};
  for (const field of fields) {
    const text = values[field.path] ?? "";
    if (text === "" || (field.kind !== "choice" && text.trim() === "")) {
      removePath(config, field.path);
      continue;
    }
    try {
      setPath(config, field.path, parse(field, text));
    } catch (error) {
      errors[field.path] = error instanceof Error ? error.message : "valeur refusée";
    }
  }
  return { config, errors };
}

/** Values applied when a field is left empty: those of the protocol, over those of the engine. */
export function merge(base: Config, override: Config): Config {
  const merged = { ...base };
  for (const [key, value] of Object.entries(override)) {
    const current = merged[key];
    merged[key] = isObject(current) && isObject(value) ? merge(current, value) : value;
  }
  return merged;
}

/** Errors of the server, placed under the field they are about. */
export function fieldErrors(error: unknown): FieldValues {
  if (!(error instanceof ApiError)) return {};
  return Object.fromEntries(error.details.map((item) => [item.field, item.message]));
}

/** The errors left once this field is being corrected. */
export const without = (errors: FieldValues, path: string): FieldValues =>
  Object.fromEntries(Object.entries(errors).filter(([name]) => name !== path));

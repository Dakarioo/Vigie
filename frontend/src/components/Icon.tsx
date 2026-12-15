import paths from "../assets/brand/icons.json";

export type IconName = keyof typeof paths;

/** Original drawings of the identity, tinted by the surrounding text. */
export function Icon({ name, size = 24 }: { name: IconName; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  );
}

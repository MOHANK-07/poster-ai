import { Place, Profile, imageUrl } from "./api";
export const address = (x: Place) =>
  [x.address, x.city, x.state, x.postal_code, x.country]
    .filter(Boolean)
    .join(", ");
export function Logo({ b }: { b: Profile }) {
  return b.logo_id ? (
    <img
      className="logo"
      src={imageUrl(b.id, b.logo_id)}
      alt={b.name + " logo"}
    />
  ) : (
    <span className="logo">{b.name.slice(0, 1).toUpperCase()}</span>
  );
}

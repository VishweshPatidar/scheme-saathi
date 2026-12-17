/**
 * Splits an official name into the short name people know and the full name. Nothing is added to the name.
 * 'Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)' -> { short: 'PM-KISAN', full: 'Pradhan Mantri Kisan Samman Nidhi' }
 */
export function splitName(name) {
  const colon = name.lastIndexOf(': ');
  if (colon > 0) return { short: name.slice(colon + 2), full: name.slice(0, colon) };
  const brackets = name.match(/^(.+?) \(([^()]+)\)(.*)$/);
  if (brackets) return { short: brackets[2], full: brackets[1] + brackets[3] };
  return { short: name, full: null };
}

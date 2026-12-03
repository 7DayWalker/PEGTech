export const DEFAULT_BUSINESS_TIME_ZONE = "Africa/Lagos";
export type BusinessTimeSettings = {
  timezone: string;
  timezone_label: string;
  today: string;
};

/** Build a display label when the API provides a timezone but no label. */
export function labelForTimeZone(timezone: string, now: Date = new Date()): string {
  try {
    const abbreviation = new Intl.DateTimeFormat("en-NG", {
      timeZone: timezone,
      timeZoneName: "short",
    }).formatToParts(now).find((part) => part.type === "timeZoneName")?.value;
    return abbreviation ? `${timezone} (${abbreviation})` : timezone;
  } catch {
    return timezone;
  }
}

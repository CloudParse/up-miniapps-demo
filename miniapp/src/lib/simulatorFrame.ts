/**
 * Returns whether the development simulator draws its phone mock.
 * `?frame=0` in the page address turns the mock off. Any other value keeps it.
 * Without the mock, the app fills the browser window between the simulated system bars.
 * Use it to check a large screen. Production always passes `true`.
 */
export function simulatorFrameFrom(search: string): boolean {
  return new URLSearchParams(search).get("frame") !== "0";
}

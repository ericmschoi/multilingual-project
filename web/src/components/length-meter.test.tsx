import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { LengthMeter } from "./length-meter";

afterEach(cleanup);

it.each([
  [0.57, "Fits", "57%"],
  [1.08, "Slightly long", "a little faster"],
  [1.4, "Too long", "Shorten it"],
])("explains a ratio of %f", (ratio, label, text) => {
  render(<LengthMeter ratio={ratio} />);
  expect(screen.getByText(label).parentElement?.textContent).toContain(text);
});

it("says when the length is an estimate", () => {
  render(<LengthMeter ratio={0.9} estimated />);
  expect(screen.getByText("Fits").parentElement?.textContent).toContain("about 90%");
});

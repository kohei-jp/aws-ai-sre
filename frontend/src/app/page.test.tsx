import { render } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import HomePage from "./page";

const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

it("/ を開くと /incidents へ移動する", () => {
  render(<HomePage />);
  expect(replace).toHaveBeenCalledExactlyOnceWith("/incidents");
});

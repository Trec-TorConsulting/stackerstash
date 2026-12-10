import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { HelpCenterPage } from "../pages/HelpCenterPage";

function renderHelp(path: string, shell?: "public" | "app") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/help" element={<HelpCenterPage shell={shell} />} />
        <Route path="/help/:slug" element={<HelpCenterPage shell={shell} />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("HelpCenterPage gaps", () => {
  it("submitting the search form keeps the query and stays on the page", () => {
    renderHelp("/help");
    const input = screen.getByLabelText("Search help") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "scan" } });
    fireEvent.submit(input.closest("form") as HTMLFormElement);
    expect(input.value).toBe("scan");
    expect(screen.getByRole("heading", { name: "Help" })).toBeInTheDocument();
  });

  it("renders only the body inside the in-app shell", () => {
    renderHelp("/help", "app");
    expect(screen.getByRole("heading", { name: "Help" })).toBeInTheDocument();
    expect(document.getElementById("main-content")).toBeNull();
  });
});

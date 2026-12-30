import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { type ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError, api } from "../lib/api";
import * as gradingApiMod from "../lib/gradingApi";
import type { GradingBatch } from "../lib/gradingApi";
import { SubmissionsPage } from "../pages/SubmissionsPage";

function renderWithProviders(ui: ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ToastProvider>{ui}</ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function makeBatch(overrides: Partial<GradingBatch> = {}): GradingBatch {
  return {
    id: "b1",
    service: "PCGS",
    submission_number: "SUB-1",
    tier_name: "Economy",
    status: "DRAFT",
    shipped_date: null,
    expected_return_date: null,
    shipping_fee: "15.00",
    insurance_fee: "5.00",
    handling_fee: "0.00",
    notes: "Careful packing",
    created_at: "2026-12-01T00:00:00Z",
    lines: [
      {
        id: "l1",
        item_id: "i1",
        item_title: "1921 Morgan Dollar",
        declared_value: "200.00",
        grading_fee: "35.00",
        variety_fee: "0.00",
        crossover_fee: "0.00",
        allocated_batch_fee: "20.00",
        returned_grade: "",
        returned_cert_number: "",
        status: "PENDING",
      },
    ],
    ...overrides,
  };
}

describe("SubmissionsPage lifecycle", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getItems").mockResolvedValue([
      { id: "i1", title: "1921 Morgan Dollar" },
      { id: "i2", title: "1916-D Mercury Dime" },
    ] as never);
    vi.spyOn(gradingApiMod, "webNfcSupported").mockReturnValue(false);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("stages multiple items, prevents duplicate staging, unstages, and creates batch", async () => {
    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([]);
    const createSpy = vi.spyOn(gradingApiMod.gradingApi, "createBatch").mockResolvedValue(makeBatch());

    renderWithProviders(<SubmissionsPage />);
    const itemSelect = await screen.findByLabelText("Vault item");
    await waitFor(() => expect(itemSelect.querySelector('option[value="i2"]')).toBeTruthy());

    fireEvent.change(itemSelect, { target: { value: "i1" } });
    fireEvent.change(screen.getByPlaceholderText("Declared $"), { target: { value: "" } });
    fireEvent.change(screen.getByPlaceholderText("Grade $"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: /Add to batch/i }));
    expect(screen.getByLabelText("Unstage 1921 Morgan Dollar")).toBeInTheDocument();

    // Duplicate stage toast
    fireEvent.change(itemSelect, { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: /Add to batch/i }));
    expect(await screen.findByText(/already staged/i)).toBeInTheDocument();

    // Add second item, unstage first, fill optional metadata, create
    fireEvent.change(itemSelect, { target: { value: "i2" } });
    fireEvent.change(screen.getByPlaceholderText("Declared $"), { target: { value: "500" } });
    fireEvent.change(screen.getByPlaceholderText("Grade $"), { target: { value: "45" } });
    fireEvent.click(screen.getByRole("button", { name: /Add to batch/i }));
    fireEvent.click(screen.getByLabelText("Unstage 1921 Morgan Dollar"));

    fireEvent.change(screen.getByPlaceholderText("Submission #"), { target: { value: "SUB-99" } });
    fireEvent.change(screen.getByPlaceholderText("Tier (e.g. Economy)"), { target: { value: "Regular" } });
    fireEvent.change(screen.getByPlaceholderText("Ship $"), { target: { value: "" } });
    fireEvent.change(screen.getByPlaceholderText("Insure $"), { target: { value: "" } });
    fireEvent.change(screen.getByPlaceholderText("Handle $"), { target: { value: "" } });
    fireEvent.change(screen.getByPlaceholderText("Notes (optional)"), { target: { value: "Rush" } });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith({
        service: "PCGS",
        submission_number: "SUB-99",
        tier_name: "Regular",
        shipping_fee: "0",
        insurance_fee: "0",
        handling_fee: "0",
        notes: "Rush",
        lines: [{ item_id: "i2", declared_value: "500", grading_fee: "45" }],
      }),
    );
    expect(await screen.findByText(/Submission batch created/i)).toBeInTheDocument();
  });

  it("filters batches, advances status, cancels, reopens, and deletes with returned warning", async () => {
    const draft = makeBatch({ id: "b1", status: "DRAFT", shipped_date: "2026-12-01", expected_return_date: "2027-01-01" });
    const returned = makeBatch({
      id: "b2",
      submission_number: "RET-2",
      status: "RETURNED",
      lines: [
        {
          ...makeBatch().lines[0],
          id: "l2",
          status: "RETURNED",
          returned_grade: "MS65",
          returned_cert_number: "777",
        },
      ],
    });
    const cancelled = makeBatch({
      id: "b3",
      submission_number: "CAN-3",
      status: "CANCELLED",
      lines: [{ ...makeBatch().lines[0], id: "l3", status: "CANCELLED" }],
    });
    const customStatus = makeBatch({
      id: "b4",
      submission_number: "CUS-4",
      status: "READY",
      shipping_fee: "",
      insurance_fee: "",
      handling_fee: "",
      notes: "",
    });
    const unknownStatus = makeBatch({ id: "b5", submission_number: "", status: "UNKNOWN_X", notes: "" });

    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([
      draft,
      returned,
      cancelled,
      customStatus,
      unknownStatus,
    ]);
    const statusSpy = vi.spyOn(gradingApiMod.gradingApi, "setStatus").mockResolvedValue(draft);
    const deleteSpy = vi
      .spyOn(gradingApiMod.gradingApi, "deleteBatch")
      .mockResolvedValue({ deleted: true, id: "b2", had_returned_lines: true });

    renderWithProviders(<SubmissionsPage />);
    expect(await screen.findByText(/MS65 · #777/)).toBeInTheDocument();

    // Filter tabs
    fireEvent.click(screen.getByRole("tab", { name: /Returned \(1\)/i }));
    expect(screen.getByText(/RET-2/)).toBeInTheDocument();
    expect(screen.queryByText(/CAN-3/)).not.toBeInTheDocument();

    // Delete returned batch shows warning; cancel closes modal; confirm deletes
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("heading", { name: "Delete Submission" })).toBeInTheDocument();
    expect(screen.getByText(/already returned/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("heading", { name: "Delete Submission" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete batch" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("b2"));
    expect(await screen.findByText(/Submission batch deleted/i)).toBeInTheDocument();

    // Cancelled tab -> Reopen
    fireEvent.click(screen.getByRole("tab", { name: /Cancelled \(1\)/i }));
    fireEvent.click(screen.getByRole("button", { name: "Reopen" }));
    await waitFor(() => expect(statusSpy).toHaveBeenCalledWith("b3", "DRAFT"));
    expect(await screen.findByText(/Submission batch reopened/i)).toBeInTheDocument();

    // Active tab -> Mark ready & Cancel batch
    fireEvent.click(screen.getByRole("tab", { name: /Active \(3\)/i }));
    fireEvent.click(screen.getByRole("button", { name: "Mark ready" }));
    await waitFor(() => expect(statusSpy).toHaveBeenCalledWith("b1", "READY"));
    fireEvent.click(screen.getAllByRole("button", { name: "Cancel batch" })[0]);
    await waitFor(() => expect(statusSpy).toHaveBeenCalledWith("b1", "CANCELLED"));

    // All tab
    fireEvent.click(screen.getByRole("tab", { name: /All \(5\)/i }));
    expect(screen.getAllByText(/UNKNOWN_X/).length).toBeGreaterThanOrEqual(1);
  });

  it("edits a batch, adds a line, removes a line, and surfaces API errors", async () => {
    const draft = makeBatch({ id: "b1", status: "DRAFT" });
    const updatedWithLine = makeBatch({
      id: "b1",
      lines: [
        ...draft.lines,
        {
          id: "l2",
          item_id: "i2",
          item_title: "1916-D Mercury Dime",
          declared_value: "500.00",
          grading_fee: "40.00",
          variety_fee: "0.00",
          crossover_fee: "0.00",
          allocated_batch_fee: "10.00",
          returned_grade: "",
          returned_cert_number: "",
          status: "PENDING",
        },
      ],
    });
    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([draft]);
    const updateSpy = vi.spyOn(gradingApiMod.gradingApi, "updateBatch").mockResolvedValue(draft);
    const addLineSpy = vi.spyOn(gradingApiMod.gradingApi, "addLine").mockResolvedValue(updatedWithLine);
    const removeLineSpy = vi.spyOn(gradingApiMod.gradingApi, "removeLine").mockResolvedValue(draft);

    renderWithProviders(<SubmissionsPage />);
    expect(await screen.findByLabelText("Remove 1921 Morgan Dollar")).toBeInTheDocument();

    // Open Edit, cancel, re-open, add item, edit fields, save
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText(/Edit PCGS submission/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    const dialogHeading = screen.getByText(/Edit PCGS submission/i);
    const dialog = dialogHeading.closest("div")!;
    const addSelect = within(dialog).getByLabelText("Add item to batch");
    fireEvent.change(addSelect, { target: { value: "i2" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Add declared $"), { target: { value: "" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Add grade $"), { target: { value: "" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add item" }));
    await waitFor(() =>
      expect(addLineSpy).toHaveBeenCalledWith("b1", {
        item_id: "i2",
        declared_value: "0",
        grading_fee: "0",
      }),
    );

    fireEvent.change(within(dialog).getByPlaceholderText("Submission #"), { target: { value: "SUB-EDITED" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Tier name"), { target: { value: "Express" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Shipping $"), { target: { value: "" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Insurance $"), { target: { value: "" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Handling $"), { target: { value: "" } });
    fireEvent.change(within(dialog).getByLabelText("Shipped date"), { target: { value: "2026-12-10" } });
    fireEvent.change(within(dialog).getByLabelText("Expected return date"), { target: { value: "2026-12-30" } });
    fireEvent.change(within(dialog).getByPlaceholderText("Notes"), { target: { value: "Edited note" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(updateSpy).toHaveBeenCalledWith("b1", {
        submission_number: "SUB-EDITED",
        tier_name: "Express",
        shipping_fee: "0",
        insurance_fee: "0",
        handling_fee: "0",
        shipped_date: "2026-12-10",
        expected_return_date: "2026-12-30",
        notes: "Edited note",
      }),
    );
    expect(await screen.findByText(/Submission batch updated/i)).toBeInTheDocument();

    // Remove line
    fireEvent.click(screen.getByLabelText("Remove 1921 Morgan Dollar"));
    await waitFor(() => expect(removeLineSpy).toHaveBeenCalledWith("b1", "l1"));
    expect(await screen.findByText(/Item removed from batch/i)).toBeInTheDocument();

    // Error paths for update, addLine, removeLine, status, delete
    vi.spyOn(gradingApiMod.gradingApi, "setStatus").mockRejectedValue(new ApiError("status boom", { status: 400 }));
    vi.spyOn(gradingApiMod.gradingApi, "updateBatch").mockRejectedValue(new Error("generic update err"));
    vi.spyOn(gradingApiMod.gradingApi, "addLine").mockRejectedValue(new ApiError("add boom", { status: 400 }));
    vi.spyOn(gradingApiMod.gradingApi, "removeLine").mockRejectedValue(new ApiError("remove boom", { status: 400 }));
    vi.spyOn(gradingApiMod.gradingApi, "deleteBatch").mockRejectedValue(new ApiError("delete boom", { status: 400 }));

    fireEvent.click(screen.getByRole("button", { name: "Cancel batch" }));
    expect(await screen.findByText("status boom")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Remove 1921 Morgan Dollar"));
    expect(await screen.findByText("remove boom")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete batch" }));
    expect(await screen.findByText("delete boom")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    const editDialog = screen.getByText(/Edit PCGS submission/i).closest("div")!;
    fireEvent.change(within(editDialog).getByLabelText("Add item to batch"), { target: { value: "i2" } });
    fireEvent.click(within(editDialog).getByRole("button", { name: "Add item" }));
    expect(await screen.findByText("add boom")).toBeInTheDocument();
    fireEvent.click(within(editDialog).getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Update failed")).toBeInTheDocument();
  });
});

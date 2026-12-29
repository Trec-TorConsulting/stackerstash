import { useQuery } from "@tanstack/react-query";
import { Mic } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { VerificationLabPanel } from "../components/VerificationLabPanel";
import { api } from "../lib/api";

export function VerificationLabPage() {
  const itemsQ = useQuery({
    queryKey: ["verification-items"],
    queryFn: () => api.getItems({ page_size: "50" }),
  });
  const items = Array.isArray(itemsQ.data) ? itemsQ.data : [];
  const [itemId, setItemId] = useState("");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <Mic className="h-6 w-6 text-amber-400" /> Verification Lab
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Specific gravity, caliper, weight, magnetic, BLE scale, and Sigma/XRF provenance logs.
        </p>
      </div>
      <select
        className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
        value={itemId}
        onChange={(e) => setItemId(e.target.value)}
      >
        <option value="">Select item</option>
        {items.map((item: { id: string; title: string; physically_verified?: boolean }) => (
          <option key={item.id} value={item.id}>
            {item.title}
            {item.physically_verified ? " ✓" : ""}
          </option>
        ))}
      </select>
      {itemId ? (
        <div className="space-y-2">
          <Link className="text-xs text-amber-300 underline" to={`/items/${itemId}`}>
            Open item detail
          </Link>
          <VerificationLabPanel
            itemId={itemId}
            item={items.find((i: { id: string }) => i.id === itemId)}
            physicallyVerified={items.find((i: { id: string }) => i.id === itemId)?.physically_verified}
          />
        </div>
      ) : (
        <p className="text-sm text-slate-500">Choose a vault item to run hardware verification.</p>
      )}
    </div>
  );
}

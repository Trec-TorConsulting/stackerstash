import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { emergencyApi } from "../lib/emergencyApi";
import { cacheContainerTag, lookupContainerTag } from "../lib/containerTagOffline";

/** Handles `stackerstash://container/<uuid>` deep links via `/container/:tagId`. */
export function ContainerTagRedirectPage() {
  const { tagId = "" } = useParams();
  const navigate = useNavigate();
  const [message, setMessage] = useState("Resolving container tag…");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const online = await emergencyApi.getTag(tagId);
        await cacheContainerTag({
          id: online.id,
          deep_link: online.deep_link,
          label: online.label,
          offline_snapshot: online.offline_snapshot,
        });
        if (!active) return;
        const containerId = online.container_id;
        navigate(`/containers?highlight=${containerId}`, { replace: true });
      } catch {
        const offline = await lookupContainerTag(tagId);
        if (!active) return;
        if (offline?.offline_snapshot?.container_id) {
          navigate(`/containers?highlight=${String(offline.offline_snapshot.container_id)}`, {
            replace: true,
          });
        } else {
          setMessage(offline ? `Offline: ${offline.label}` : "Container tag not found");
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [tagId, navigate]);

  return (
    <div className="min-h-[40vh] flex flex-col items-center justify-center gap-3 text-slate-300 text-sm">
      <p>{message}</p>
      <Link className="text-amber-300 underline" to="/containers">
        Back to containers
      </Link>
    </div>
  );
}

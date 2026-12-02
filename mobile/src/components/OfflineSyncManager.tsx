import React, { useEffect, useRef } from 'react';
import NetInfo from '@react-native-community/netinfo';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import { processOfflineQueue, getOfflineQueue } from '../services/offlineQueue';

/** Replays the offline scan queue whenever connectivity (re)appears for the active session. */
export const OfflineSyncManager: React.FC = () => {
  const { user, currentWorkspace } = useAuth();
  const queryClient = useQueryClient();
  const runningRef = useRef(false);

  useEffect(() => {
    if (!user?.id || !currentWorkspace?.id) return undefined;
    const userId = user.id;
    const workspaceId = currentWorkspace.id;

    const run = async () => {
      if (runningRef.current) return;
      const pending = await getOfflineQueue();
      if (!pending.some((q) => q.userId === userId && q.workspaceId === workspaceId)) return;
      runningRef.current = true;
      try {
        const res = await processOfflineQueue({ userId, workspaceId });
        if (res.synced > 0) {
          queryClient.invalidateQueries({ queryKey: ['items'] });
          queryClient.invalidateQueries({ queryKey: ['summary'] });
        }
      } finally {
        runningRef.current = false;
      }
    };

    void run();
    const unsub = NetInfo.addEventListener((state) => {
      if (state.isConnected !== false && state.isInternetReachable !== false) {
        void run();
      }
    });
    return () => unsub();
  }, [user?.id, currentWorkspace?.id, queryClient]);

  return null;
};

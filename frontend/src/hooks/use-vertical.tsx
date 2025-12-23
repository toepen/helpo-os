import { useMemo } from "react";
import { useAuth } from "@/hooks/use-auth";
import { resolveVerticalId, verticalRegistry } from "@/config/verticals";

export const useVertical = () => {
  const { user } = useAuth();
  const verticalId = useMemo(() => resolveVerticalId(user?.businessType), [user?.businessType]);
  const vertical = verticalRegistry[verticalId];

  return { verticalId, vertical };
};

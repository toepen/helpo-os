import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/hooks/use-auth";

export const ProtectedRoute = ({ children }: { children: JSX.Element }) => {
  const { user, isLoading, needsOnboarding } = useAuth();
  const location = useLocation();
  if (isLoading) return null;
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  if (needsOnboarding) {
    return <Navigate to="/onboarding" replace />;
  }
  return children;
};

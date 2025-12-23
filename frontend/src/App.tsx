import { Navigate, Route, Routes } from "react-router-dom";

import { DashboardLayout } from "./components/layout/dashboard-layout";
import { ProtectedRoute } from "./features/auth/protected-route";
import { HomePage } from "./features/auth/home-page";
import { LoginPage } from "./features/auth/login-page";
import { OnboardingPage } from "./features/auth/onboarding-page";
import { MenuPage } from "./features/shop/menu-page";
import { SuccessPage } from "./features/shop/success-page";
import { OrderPage } from "./features/shop/order-page";
import { DriverLoginPage } from "./features/driver/driver-login";
import { DriverOrdersPage } from "./features/driver/driver-orders";
import { DriverDownloadPage } from "./features/driver/driver-download-page";
import { OrderTrackPage } from "./features/track/order-track-page";
import { useVertical } from "./hooks/use-vertical";
import { useTenantSettings } from "./hooks/use-tenant-settings";

const App = () => {
  const { vertical } = useVertical();
  const { data: settings } = useTenantSettings();
  const dashboardRoutes = vertical.routes.filter(
    (route) => !(route.featureFlag && settings?.feature_flags?.[route.featureFlag] === false),
  );

  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/onboarding" element={<OnboardingPage />} />
      <Route path="/driver/login" element={<DriverLoginPage />} />
      <Route path="/driver/orders" element={<DriverOrdersPage />} />
      <Route path="/driver/download" element={<DriverDownloadPage />} />
      <Route path="/s/:tenantId" element={<MenuPage />} />
      <Route path="/s/:tenantId/success" element={<SuccessPage />} />
      <Route path="/s/:tenantId/order/:orderCode" element={<OrderPage />} />
      <Route path="/s/:tenantId/track/:orderCode" element={<OrderTrackPage />} />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        {dashboardRoutes.map((route, idx) =>
          route.index ? (
            <Route key={`index-${idx}`} index element={route.element} />
          ) : (
            <Route key={route.path} path={route.path} element={route.element} />
          ),
        )}
      </Route>
      <Route path="*" element={<Navigate to="/login" />} />
    </Routes>
  );
};

export default App;

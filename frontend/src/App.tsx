import { Navigate, Route, Routes } from "react-router-dom";

import { DashboardLayout } from "./components/layout/dashboard-layout";
import { ProtectedRoute } from "./features/auth/protected-route";
import { HomePage } from "./features/auth/home-page";
import { LoginPage } from "./features/auth/login-page";
import { OnboardingPage } from "./features/auth/onboarding-page";
import { KanbanBoard } from "./features/kanban/board";
import { MenuManager } from "./features/menu/menu-manager";
import { MenuImportWizard } from "./features/menu/menu-import";
import { SettingsPage } from "./features/settings/settings-page";
import { ReportsPage } from "./features/reports/reports-page";
import { BroadcastsPage } from "./features/broadcasts/broadcasts-page";
import { ReviewsPage } from "./features/reviews/reviews-page";
import { BotSimulatorPage } from "./features/preview/bot-simulator-page";
import { MenuPage } from "./features/shop/menu-page";
import { SuccessPage } from "./features/shop/success-page";

const App = () => {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/onboarding" element={<OnboardingPage />} />
      <Route path="/s/:tenantId" element={<MenuPage />} />
      <Route path="/s/:tenantId/success" element={<SuccessPage />} />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard/orders" replace />} />
        <Route path="orders" element={<KanbanBoard />} />
        <Route
          path="menu"
          element={
            <div className="space-y-4">
              <MenuImportWizard />
              <MenuManager />
            </div>
          }
        />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="broadcasts" element={<BroadcastsPage />} />
        <Route path="reviews" element={<ReviewsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="bot" element={<BotSimulatorPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/login" />} />
    </Routes>
  );
};

export default App;

import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import Navbar from "./components/Navbar";
import ProtectedRoute from "./components/ProtectedRoute";
import Spinner from "./components/Spinner";
import { useAuth } from "./context/AuthContext";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";
import RegisterPage from "./pages/RegisterPage";

const ComparePage = lazy(() => import("./pages/ComparePage"));
const ForgotPasswordPage = lazy(() => import("./pages/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("./pages/ResetPasswordPage"));
const VerifyEmailPage = lazy(() => import("./pages/VerifyEmailPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const HistoryPage = lazy(() => import("./pages/HistoryPage"));
const NewResearchPage = lazy(() => import("./pages/NewResearchPage"));
const ReportPage = lazy(() => import("./pages/ReportPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const UsagePage = lazy(() => import("./pages/UsagePage"));
const ClaimsPage = lazy(() => import("./pages/project/ClaimsPage"));
const EvidencePage = lazy(() => import("./pages/project/EvidencePage"));
const GraphPage = lazy(() => import("./pages/project/GraphPage"));
const ProjectLayout = lazy(() => import("./pages/project/ProjectLayout"));
const WorkspacePage = lazy(() => import("./pages/project/WorkspacePage"));

/** "/" is the marketing page for visitors; signed-in users go to their dashboard. */
function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Loading…" />;
  return user ? <Navigate to="/dashboard" replace /> : <LandingPage />;
}

function PublicLayout({ children }) {
  return (
    <div className="min-h-screen">
      <Navbar />
      {children}
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<Spinner label="Loading…" />}>
    <Routes>
      <Route path="/" element={<PublicLayout><Home /></PublicLayout>} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/shared/:token" element={<ReportPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/research/new" element={<NewResearchPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/usage" element={<UsagePage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/research/:id" element={<ProjectLayout />}>
            <Route index element={<WorkspacePage />} />
            <Route path="claims" element={<ClaimsPage />} />
            <Route path="evidence" element={<EvidencePage />} />
            <Route path="graph" element={<GraphPage />} />
          </Route>
          <Route path="/research/:id/report" element={<ReportPage />} />
        </Route>
      </Route>
      <Route path="*" element={<PublicLayout><NotFoundPage /></PublicLayout>} />
    </Routes>
    </Suspense>
  );
}

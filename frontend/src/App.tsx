import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { ProtectedRoute } from "@/components/layout/ProtectedRoute";
import { ApiExplorerPage } from "@/pages/ApiExplorerPage";
import { ArchitecturePage } from "@/pages/ArchitecturePage";
import { AssistantPage } from "@/pages/AssistantPage";
import { DependenciesPage } from "@/pages/DependenciesPage";
import { LoginPage } from "@/pages/LoginPage";
import { PerformancePage } from "@/pages/PerformancePage";
import { ProjectOverviewPage } from "@/pages/ProjectOverviewPage";
import { ProjectPermissionsPage } from "@/pages/ProjectPermissionsPage";
import { ProjectSettingsPage } from "@/pages/ProjectSettingsPage";
import { ProjectsPage } from "@/pages/ProjectsPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { ResourcesPage } from "@/pages/ResourcesPage";
import { SecurityPage } from "@/pages/SecurityPage";
import { SourceExplorerPage } from "@/pages/SourceExplorerPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/" element={<Navigate to="/projects" replace />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:projectId" element={<ProjectOverviewPage />} />
          <Route path="/projects/:projectId/source" element={<SourceExplorerPage />} />
          <Route path="/projects/:projectId/api" element={<ApiExplorerPage />} />
          <Route path="/projects/:projectId/resources" element={<ResourcesPage />} />
          <Route path="/projects/:projectId/architecture" element={<ArchitecturePage />} />
          <Route path="/projects/:projectId/permissions" element={<ProjectPermissionsPage />} />
          <Route path="/projects/:projectId/dependencies" element={<DependenciesPage />} />
          <Route path="/projects/:projectId/security" element={<SecurityPage />} />
          <Route path="/projects/:projectId/performance" element={<PerformancePage />} />
          <Route path="/projects/:projectId/assistant" element={<AssistantPage />} />
          <Route path="/projects/:projectId/reports" element={<ReportsPage />} />
          <Route path="/projects/:projectId/settings" element={<ProjectSettingsPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/projects" replace />} />
    </Routes>
  );
}

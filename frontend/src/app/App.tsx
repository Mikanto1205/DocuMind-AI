import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "@/app/AppLayout";
import ProtectedRoute from "@/app/ProtectedRoute";
import Login from "@/features/auth/pages/Login";
import Dashboard from "@/features/dashboard/pages/Dashboard";
import Upload from "@/features/documents/pages/Upload";
import Documents from "@/features/documents/pages/Documents";
import DocumentDetail from "@/features/documents/pages/DocumentDetail";
import Exceptions from "@/features/exceptions/pages/Exceptions";
import Anomalies from "@/features/anomalies/pages/Anomalies";
import Analyses from "@/features/analyses/pages/Analyses";
import Integrations from "@/features/integrations/pages/Integrations";
import Insights from "@/features/insights/pages/Insights";
import Quality from "@/features/quality/pages/Quality";
import Assistant from "@/features/assistant/pages/Assistant";
import Settings from "@/features/settings/pages/Settings";

const WRITERS = ["operateur", "superviseur", "admin"] as const;
const SUPERVISION = ["admin", "superviseur", "auditeur"] as const;

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Dashboard />} />
        <Route
          path="upload"
          element={
            <ProtectedRoute roles={[...WRITERS]}>
              <Upload />
            </ProtectedRoute>
          }
        />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/:id" element={<DocumentDetail />} />
        <Route
          path="validation"
          element={
            <ProtectedRoute roles={[...WRITERS]}>
              <Documents queue />
            </ProtectedRoute>
          }
        />
        <Route
          path="exceptions"
          element={
            <ProtectedRoute roles={[...WRITERS]}>
              <Exceptions />
            </ProtectedRoute>
          }
        />
        <Route
          path="analyses"
          element={
            <ProtectedRoute roles={[...SUPERVISION]}>
              <Analyses />
            </ProtectedRoute>
          }
        />
        {/* Anciennes adresses des piliers : redirigées vers la page centrale (favoris et liens conservés) */}
        <Route path="finance" element={<Navigate to="/analyses?pilier=finance" replace />} />
        <Route path="contracts" element={<Navigate to="/analyses?pilier=contrats" replace />} />
        <Route path="anomalies" element={<Anomalies />} />
        <Route path="integrations" element={<Integrations />} />
        <Route
          path="insights"
          element={
            <ProtectedRoute roles={[...SUPERVISION]}>
              <Insights />
            </ProtectedRoute>
          }
        />
        <Route
          path="quality"
          element={
            <ProtectedRoute roles={[...SUPERVISION]}>
              <Quality />
            </ProtectedRoute>
          }
        />
        <Route path="assistant" element={<Assistant />} />
        <Route
          path="settings"
          element={
            <ProtectedRoute roles={[...SUPERVISION]}>
              <Settings />
            </ProtectedRoute>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

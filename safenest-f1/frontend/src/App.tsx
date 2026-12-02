import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { AppShell } from "@/components/layout/AppShell";
import { useAuthStore } from "@/store/AuthStore";
import { useMe } from "@/hooks/api";
import { useLiveSync } from "@/hooks/useLiveSync";
import { Skeleton } from "@/components/ui";
import LoginPage from "@/pages/Login";
import ResetPage from "@/pages/Reset";
import OwnerHomePage from "@/pages/OwnerHome";
import StaffOpsPage from "@/pages/StaffOps";
import CityMapPage from "@/pages/CityMap";
import HouseSheetPage from "@/pages/HouseSheet";
import FloorMapPage from "@/pages/FloorMap";
import RoomProfilePage from "@/pages/RoomProfile";
import DeviceListPage from "@/pages/DeviceList";
import AlertsPage from "@/pages/Alerts";
import AlertDetailPage from "@/pages/AlertDetail";
import ReportsPage from "@/pages/Reports";
import SettingsPage from "@/pages/Settings";
import SystemHealthPage from "@/pages/SystemHealth";
import ForbiddenPage from "@/pages/Forbidden";
import AlertLinkPage from "@/pages/AlertLink";
import BackupsPage from "@/pages/Backups";
import ModelsPage from "@/pages/f3/Models";
import RoutinePage from "@/pages/f3/Routine";
import SimulatorPage from "@/pages/f3/Simulator";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.accessToken);
  const loc = useLocation();
  useLiveSync();
  if (!token) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

/** Decision Table 4: the home page after login comes from the server (/auth/me landing). */
function Landing() {
  const { data, isLoading } = useMe();
  if (isLoading || !data) return <div className="space-y-4"><Skeleton className="h-10 w-64" /><Skeleton className="h-64" /></div>;
  return <Navigate to={data.landing} replace />;
}

export default function App() {
  return (
    <>
      <Toaster position="top-right" richColors closeButton toastOptions={{ style: { fontFamily: "var(--font-sans)" } }} />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/reset" element={<ResetPage />} />
        <Route path="/a/:token" element={<AlertLinkPage />} />
        <Route element={<RequireAuth><AppShell /></RequireAuth>}>
          <Route index element={<Landing />} />
          <Route path="/home/:houseId" element={<OwnerHomePage />} />
          <Route path="/ops" element={<StaffOpsPage />} />
          <Route path="/map" element={<CityMapPage />} />
          <Route path="/houses/new" element={<HouseSheetPage />} />
          <Route path="/houses/:houseId/edit" element={<HouseSheetPage />} />
          <Route path="/houses/:houseId/floor" element={<FloorMapPage />} />
          <Route path="/houses/:houseId/rooms/:roomId" element={<RoomProfilePage />} />
          <Route path="/houses/:houseId/devices" element={<DeviceListPage />} />
          <Route path="/devices" element={<DeviceListPage />} />
          <Route path="/floor" element={<FloorMapPage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/alerts/:alertId" element={<AlertDetailPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/health" element={<SystemHealthPage />} />
          <Route path="/backups" element={<BackupsPage />} />
          <Route path="/routine" element={<RoutinePage />} />
          <Route path="/ai" element={<ModelsPage />} />
          <Route path="/simulator" element={<SimulatorPage />} />
          <Route path="/forbidden" element={<ForbiddenPage />} />
          <Route path="*" element={<ForbiddenPage notFound />} />
        </Route>
      </Routes>
    </>
  );
}

import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import { GuestOnly, RequireAuth } from "./components/RouteGuards";
import Account from "./pages/Account";
import GroupForm from "./pages/GroupForm";
import Groups from "./pages/Groups";
import Home from "./pages/Home";
import Login from "./pages/Login";
import NotFound from "./pages/NotFound";
import { PreviewDashboard, PreviewHouseholds, PreviewJoin } from "./pages/Previews";
import Privacy from "./pages/Privacy";
import Signup from "./pages/Signup";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
        <Route path="/signup" element={<GuestOnly><Signup /></GuestOnly>} />
        <Route path="/account" element={<RequireAuth><Account /></RequireAuth>} />
        <Route path="/groups" element={<RequireAuth><Groups /></RequireAuth>} />
        <Route path="/groups/new" element={<RequireAuth><GroupForm /></RequireAuth>} />
        <Route path="/groups/:id/edit" element={<RequireAuth><GroupForm /></RequireAuth>} />

        {/* Design previews: not connected to data yet. */}
        <Route path="/preview/join" element={<PreviewJoin />} />
        <Route path="/preview/groups" element={<Navigate to="/groups" replace />} />
        <Route path="/preview/groups/create" element={<Navigate to="/groups/new" replace />} />
        <Route path="/preview/households" element={<PreviewHouseholds />} />
        <Route path="/preview/dashboard" element={<PreviewDashboard />} />
        <Route path="/preview/login" element={<Navigate to="/login" replace />} />
        <Route path="/preview/signup" element={<Navigate to="/signup" replace />} />

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Layout>
  );
}

import { Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import { GuestOnly, RequireAuth } from "./components/RouteGuards";
import Account from "./pages/Account";
import CaptainMap from "./pages/CaptainMap";
import GroupForm from "./pages/GroupForm";
import Groups from "./pages/Groups";
import Home from "./pages/Home";
import HouseholdForm from "./pages/HouseholdForm";
import Households from "./pages/Households";
import Join from "./pages/Join";
import Login from "./pages/Login";
import NotFound from "./pages/NotFound";
import Privacy from "./pages/Privacy";
import Signup from "./pages/Signup";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/join" element={<Join />} />
        <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
        <Route path="/signup" element={<GuestOnly><Signup /></GuestOnly>} />
        <Route path="/account" element={<RequireAuth><Account /></RequireAuth>} />
        <Route path="/groups" element={<RequireAuth><Groups /></RequireAuth>} />
        <Route path="/groups/new" element={<RequireAuth><GroupForm /></RequireAuth>} />
        <Route path="/groups/:id/dashboard" element={<RequireAuth><CaptainMap /></RequireAuth>} />
        <Route path="/groups/:id/edit" element={<RequireAuth><GroupForm /></RequireAuth>} />
        <Route path="/groups/:groupId/households" element={<RequireAuth><Households /></RequireAuth>} />
        <Route path="/households/:id/edit" element={<RequireAuth><HouseholdForm /></RequireAuth>} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Layout>
  );
}

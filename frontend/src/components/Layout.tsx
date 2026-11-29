import { ReactNode, useEffect } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import logo from "../assets/logo.png";
import { useAuth } from "../auth";
import { useFlash } from "../flash";

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logOut } = useAuth();
  const { flash, flashNext } = useFlash();
  const navigate = useNavigate();
  const location = useLocation();

  // Scroll to #how-it-works and similar anchors after navigation.
  useEffect(() => {
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }, [location]);

  async function handleLogOut() {
    await logOut();
    flashNext({ text: "You have logged out.", kind: "info" });
    navigate("/");
  }

  return (
    <>
      <header className="site-header">
        <div className="nav">
          <Link className="brand" to="/">
            <img src={logo} alt="" width={32} height={32} />
            <span>roll call.</span>
          </Link>
          <nav aria-label="Main navigation">
            <Link to="/#how-it-works">How it works</Link>
            {user ? (
              <>
                <Link to="/groups">My groups</Link>
                <Link className="nav-user" to="/account">
                  {user.name}
                </Link>
                <button type="button" className="button outline" onClick={handleLogOut}>
                  Log out
                </button>
              </>
            ) : (
              <Link className="button outline" to="/login">
                Log in
              </Link>
            )}
          </nav>
        </div>
      </header>
      {flash && (
        <div className="flashes wrap">
          <p className={`flash flash-${flash.kind}`} role="status">
            {flash.text}
          </p>
        </div>
      )}
      {children}
      <footer className="site-footer">
        <div className="wrap">
          <h2>Good neighbours check in.</h2>
          <p>Built for communities. Accessible from any SMS-capable phone.</p>
          <div className="footer-bottom">
            <p>Roll Call complements official evacuation alerts. Follow official evacuation instructions.</p>
            <Link to="/privacy">Privacy</Link>
          </div>
        </div>
      </footer>
    </>
  );
}

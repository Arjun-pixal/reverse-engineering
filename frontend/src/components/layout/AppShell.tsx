import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  Activity,
  Bot,
  ChevronLeft,
  ChevronRight,
  Code2,
  FileBarChart2,
  FolderArchive,
  FolderKanban,
  Gauge,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Moon,
  Network,
  PackageCheck,
  Settings,
  ShieldAlert,
  Sun,
  Webhook,
} from "lucide-react";
import { useAuthStore } from "@/store/authStore";
import { useThemeStore } from "@/store/themeStore";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const PROJECT_NAV = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "source", label: "Source Explorer", icon: Code2 },
  { key: "api", label: "API Explorer", icon: Webhook },
  { key: "resources", label: "Resources", icon: FolderArchive },
  { key: "architecture", label: "Architecture", icon: Network },
  { key: "permissions", label: "Permissions", icon: KeyRound },
  { key: "dependencies", label: "Dependencies", icon: PackageCheck },
  { key: "security", label: "Security", icon: ShieldAlert },
  { key: "performance", label: "Performance", icon: Gauge },
  { key: "assistant", label: "AI Assistant", icon: Bot },
  { key: "reports", label: "Reports", icon: FileBarChart2 },
  { key: "settings", label: "Settings", icon: Settings },
];

export function AppShell() {
  const [collapsed, setCollapsed] = useState(false);
  const { projectId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const theme = useThemeStore((s) => s.theme);
  const toggleTheme = useThemeStore((s) => s.toggleTheme);

  const isInsideProject = Boolean(projectId && location.pathname.startsWith("/projects/"));

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    <div className="flex h-screen w-full overflow-hidden bg-background text-foreground">
      <aside
        className={cn(
          "flex flex-col border-r border-border bg-card transition-all duration-200",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3">
          <Link to="/projects" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <Activity className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="truncate">
                <p className="truncate text-sm font-semibold leading-tight">Reverse AI Studio</p>
                <p className="truncate text-[10px] text-muted-foreground">Static APK Platform</p>
              </div>
            )}
          </Link>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 shrink-0"
            onClick={() => setCollapsed((v) => !v)}
            aria-label="Toggle sidebar"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </Button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-2">
          <NavLink
            to="/projects"
            end
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary/15 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground"
              )
            }
          >
            <FolderKanban className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Projects</span>}
          </NavLink>

          {isInsideProject && projectId && (
            <div className="mt-4 space-y-1 border-t border-border pt-3">
              {!collapsed && (
                <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Analysis Workspace
                </p>
              )}
              {PROJECT_NAV.map((item) => {
                const Icon = item.icon;
                const to =
                  item.key === "overview"
                    ? `/projects/${projectId}`
                    : `/projects/${projectId}/${item.key}`;
                return (
                  <NavLink
                    key={item.key}
                    to={to}
                    end={item.key === "overview"}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center justify-between rounded-md px-2.5 py-1.5 text-sm transition-colors",
                        isActive
                          ? "bg-primary/15 font-medium text-primary"
                          : "text-muted-foreground hover:bg-accent hover:text-foreground"
                      )
                    }
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </span>
                  </NavLink>
                );
              })}
            </div>
          )}
        </nav>

        <div className="border-t border-border p-2">
          <div className="flex items-center justify-between gap-2 px-1 py-1">
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-xs font-medium">{user?.full_name}</p>
                <p className="truncate text-[11px] text-muted-foreground">{user?.email}</p>
              </div>
            )}
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8 shrink-0"
              onClick={handleLogout}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </aside>

      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-14 items-center justify-between border-b border-border bg-card/60 px-6">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span className="inline-flex h-2 w-2 rounded-full bg-emerald-500" />
            <span>Evidence-based static analysis • APKs are never executed</span>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={toggleTheme}
            aria-label="Toggle color theme"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </Button>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

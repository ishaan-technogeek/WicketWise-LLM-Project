"use client";

import { type ComponentType, useId, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Brain,
  Contact2,
  File,
  Flame,
  Info,
  ListOrdered,
  LogOut,
  Moon,
  Search,
  Sun,
  type LucideIcon,
} from "lucide-react";
import { useTheme } from "next-themes";

import { AboutUs } from "@/components/AboutUs";
import { ContactUs } from "@/components/ContactUs";
import { GenerateSummary } from "@/components/GenerateSummary";
import { HeadToHeadAnalyzer } from "@/components/HeadToHeadAnalyzer";
import { PastInsights } from "@/components/PastInsights";
import { PastQueries } from "@/components/PastQueries";
import { QueryAnswering } from "@/components/QueryAnswering";
import { WhatIfScenarios } from "@/components/WhatIfScenarios";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { DashboardProvider, useDashboardContext } from "@/contexts/dashboard-context";

type NavItem = { name: string; component: ComponentType; icon: LucideIcon };
type NavGroup = { label: string; items: NavItem[] };

const NAV_GROUPS: NavGroup[] = [
  {
    label: "History",
    items: [
      { name: "Past Insights", component: PastInsights, icon: File },
      { name: "Past Queries", component: PastQueries, icon: ListOrdered },
    ],
  },
  {
    label: "Features",
    items: [
      { name: "Generate Summary", component: GenerateSummary, icon: Flame },
      { name: "Head-to-Head Analyzer", component: HeadToHeadAnalyzer, icon: Search },
      { name: "Query Answering", component: QueryAnswering, icon: ListOrdered },
      { name: "What-If Scenarios", component: WhatIfScenarios, icon: Brain },
    ],
  },
  {
    label: "Support",
    items: [
      { name: "Contact Us", component: ContactUs, icon: Contact2 },
      { name: "About Us", component: AboutUs, icon: Info },
    ],
  },
];

// Built once at module load: selection used to resolve through three sequential Array.find calls
// on every render (js-index-maps).
const PANEL_BY_NAME = new Map<string, ComponentType>(
  NAV_GROUPS.flatMap((group) =>
    group.items.map((item): [string, ComponentType] => [item.name, item.component]),
  ),
);

const QUICK_START = [
  "Generate Summary",
  "Head-to-Head Analyzer",
  "Query Answering",
  "What-If Scenarios",
];

export default function Dashboard() {
  return (
    <DashboardProvider>
      <SidebarProvider>
        <DashboardShell />
      </SidebarProvider>
    </DashboardProvider>
  );
}

// Separate from Dashboard because it consumes the context that Dashboard provides.
function DashboardShell() {
  const [selectedFeature, setSelectedFeature] = useState<string | null>(null);
  const router = useRouter();
  const { clearHistory } = useDashboardContext();
  const { setOpenMobile } = useSidebar();

  // On mobile the sidebar is a Radix Sheet: without closing it the chosen panel stays behind a
  // modal overlay, with <main> aria-hidden and the page inert (fe-7). Closing belongs in the
  // click handler, not an effect (rerender-move-effect-to-event), and setOpenMobile is a no-op
  // on desktop, so no breakpoint branching is needed.
  const selectFeature = (name: string) => {
    setSelectedFeature(name);
    setOpenMobile(false);
  };

  const handleLogout = () => {
    // Otherwise the next person on a shared machine reads the previous user's history (fe-15).
    clearHistory();
    router.push("/");
  };

  return (
    <>
      <Sidebar>
        <SidebarContent className="mt-4">
          {/* A real landmark: the eight feature buttons used to sit in anonymous generic
              containers, so a screen-reader user got no navigation region to jump to and no way
              to tell the sidebar from page content. */}
          <nav aria-label="Features and history">
            {NAV_GROUPS.map((group) => (
              <SidebarGroup key={group.label}>
                <SidebarGroupLabel>{group.label}</SidebarGroupLabel>
                <SidebarMenu>
                  {group.items.map((item) => {
                    const isActive = selectedFeature === item.name;
                    return (
                      <SidebarMenuItem key={item.name}>
                        <SidebarMenuButton
                          onClick={() => selectFeature(item.name)}
                          isActive={isActive}
                          aria-current={isActive ? "page" : undefined}
                        >
                          <item.icon className="mr-2 h-4 w-4" />
                          {item.name}
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    );
                  })}
                </SidebarMenu>
              </SidebarGroup>
            ))}
          </nav>
        </SidebarContent>
      </Sidebar>

      <div className="flex min-h-svh flex-1 flex-col">
        {/* sticky, not fixed: a fixed header needs a hardcoded left offset duplicating
            SIDEBAR_WIDTH plus a matching mt-16 on <main>, and the 64px guess is wrong as soon as
            a long title wraps to two lines on a phone, hiding the top of the panel behind the
            header (fe-7). In normal flow the sidebar gap div reserves the width for us. */}
        <header className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b bg-background p-4">
          {/* Visible at every breakpoint, not md:hidden: SidebarProvider registers a global
              Cmd/Ctrl+B toggle, so a desktop user who hits Firefox's bookmarks shortcut (or
              types a reflexive "bold") loses the whole navigation. Without a trigger the only
              ways back are knowing the shortcut or reloading. */}
          <SidebarTrigger />
          {/* The product name, not the selected feature: each panel already titles itself with
              an <h2>, so a dynamic <h1> made every screen announce its name twice. */}
          <h1 className="flex-1 text-center text-2xl font-semibold">WicketWise</h1>
          <ThemeToggle />
          <ProfileDropdown onLogout={handleLogout} />
        </header>

        <main className="h-full p-4">
          {selectedFeature === null ? (
            <div className="flex h-full flex-col items-center justify-center space-y-4">
              <h2 className="text-3xl font-semibold">Hi User!</h2>
              <p className="text-muted-foreground">
                Welcome to WicketWise - your personal IPL data assistant.
              </p>
              <div className="flex flex-wrap justify-center gap-4">
                {QUICK_START.map((name) => (
                  <Button key={name} onClick={() => selectFeature(name)}>
                    {name === "Head-to-Head Analyzer" ? "Head-to-Head" : name}
                  </Button>
                ))}
              </div>
            </div>
          ) : (
            <FeaturePanel name={selectedFeature} />
          )}
        </main>
      </div>
    </>
  );
}

// A component rather than a useCallback that returns JSX: memoising a render function hides the
// branch from React and memoises nothing (fe-20, fe-24).
function FeaturePanel({ name }: { name: string }) {
  const Panel = PANEL_BY_NAME.get(name);

  if (!Panel) {
    return <p>Feature not found.</p>;
  }

  return (
    <div className="h-full">
      <Panel />
    </div>
  );
}

function ProfileDropdown({ onLogout }: { onLogout: () => void }) {
  const [isEditing, setIsEditing] = useState(false);
  const [profile, setProfile] = useState({ name: "User", email: "user@example.com" });
  const [tempProfile, setTempProfile] = useState(profile);
  const nameId = useId();
  const emailId = useId();

  // Reset on open in the event handler, not an effect (rerender-move-effect-to-event): without
  // it, edits discarded with Cancel reappeared the next time the dialog opened (fe-11).
  const openEditor = () => {
    setTempProfile(profile);
    setIsEditing(true);
  };

  const handleSave = () => {
    setProfile(tempProfile);
    setIsEditing(false);
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" className="h-8 w-8 rounded-full p-0">
            <Avatar className="h-8 w-8">
              <AvatarImage src="https://picsum.photos/id/11/50/50" alt="" />
              <AvatarFallback>{profile.name.charAt(0)}</AvatarFallback>
            </Avatar>
            <span className="sr-only">Open profile menu</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-56" align="end">
          <DropdownMenuItem onSelect={openEditor}>View/Edit Profile</DropdownMenuItem>
          <DropdownMenuItem onSelect={onLogout}>
            <LogOut className="mr-2 h-4 w-4" />
            Logout
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Radix Dialog, not a hand-rolled overlay: this brings dialog semantics, a focus trap,
          focus restore and Esc-to-close for free (fe-11). */}
      <Dialog open={isEditing} onOpenChange={setIsEditing}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Edit Profile</DialogTitle>
            <DialogDescription>
              Update the name and email shown in WicketWise on this device.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-4">
            <div className="grid gap-2">
              <Label htmlFor={nameId}>Name</Label>
              <Input
                id={nameId}
                type="text"
                value={tempProfile.name}
                onChange={(e) => setTempProfile((prev) => ({ ...prev, name: e.target.value }))}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor={emailId}>Email</Label>
              <Input
                id={emailId}
                type="email"
                value={tempProfile.email}
                onChange={(e) => setTempProfile((prev) => ({ ...prev, email: e.target.value }))}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setIsEditing(false)}>
              Cancel
            </Button>
            <Button onClick={handleSave}>Save Changes</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ThemeToggle() {
  // resolvedTheme, not theme: under enableSystem `theme` is "system", so the old
  // `theme === "light" ? "dark" : "light"` made the first click a no-op (fe-4).
  const { resolvedTheme, setTheme } = useTheme();

  // No `mounted` guard and no flicker: next-themes puts the class on <html> from an inline
  // script before hydration, so CSS picks the right icon on the first paint
  // (rendering-hydration-no-flicker).
  return (
    <Button
      variant="ghost"
      className="h-8 w-8 rounded-full p-0"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
    >
      <Moon className="h-5 w-5 dark:hidden" />
      <Sun className="hidden h-5 w-5 dark:block" />
      <span className="sr-only">Toggle dark mode</span>
    </Button>
  );
}

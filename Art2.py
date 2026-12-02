"use client";

import React, { useEffect, useState } from "react";
import {
  LayoutDashboard,
  Monitor,
  User,
  ClipboardList,
  FileText,
  ChevronRight,
  ChevronLeft,
  ShieldHalfIcon,
} from "lucide-react";
import { usePathname } from "next/navigation";
import { useRole } from "@/lib/RoleContext";
import Image from "next/image";
import Link from "next/link";
import Tooltip from "@/components/Tooltip";

import logoDark from "@/assets/images/logo-dark.png";

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen?: (value: boolean) => void;
}

export default function SideBar({ sidebarOpen, setSidebarOpen }: SidebarProps) {
  const [expandedItems, setExpandedItems] = useState<number[]>([]);
  const { currentRole } = useRole();
  const roleId = currentRole?.id || "";
  const pathname = usePathname();

  const links = [
    // {
    //   name: "Dashboards",
    //   href: "/coming-soon",
    //   icon: <LayoutDashboard className="w-5 h-5" />,
    //   roles: [
    //     "system super admin",
    //     "client admin",
    //     "solution team",
    //     "coordinator",
    //     "tester",
    //     "super user",
    //     "security analyst",
    //     "security resource",
    //     "security architect",
    //     "privacy analyst",
    //     "ipg privacy leadership",
    //     "secure code contact analyst",
    //     "privacy lead",
    //     "pen test team",
    //     "gisg leadership",
    //     "support team",
    //     "leadership read only",
    //   ],
    // },
    {
      name: "System",
      icon: <Monitor className="w-5 h-5" />,
      // roles: ["system super admin", "coordinator"],
      roles: ["system super admin"],
      children: [
        { name: "Roles", href: "/roles", roles: ["system super admin"] },
        {
          name: "Permissions",
          href: "/permissions",
          roles: ["system super admin"],
        },
      ],
    },
    {
      name: "Users",
      href: "/users",
      icon: <User className="w-5 h-5" />,
      roles: ["system super admin"],
    },
    {
      name: "Requests",
      href: "/requests",
      icon: <ClipboardList className="w-5 h-5" />,
      roles: [
        "system super admin",
        "client admin",
        "solution team",
        "coordinator",
        "tester",
        "super user",
        "security analyst",
        "security resource",
        "security architect",
        "privacy analyst",
        "ipg privacy leadership",
        "secure code contact analyst",
        "privacy lead",
        "pen test team",
        "gisg leadership",
        "support team",
        "leadership read only",
      ],
    },
    {
      name: "Application Risk Posture",
      href: "/risk",
      icon: <ShieldHalfIcon className="size-5" />,
      roles: [
        "system super admin",
        "client admin",
        "solution team",
        "coordinator",
        "tester",
        "super user",
        "security analyst",
        "security resource",
        "security architect",
        "privacy analyst",
        "ipg privacy leadership",
        "secure code contact analyst",
        "privacy lead",
        "pen test team",
        "gisg leadership",
        "support team",
        "leadership read only",
      ],
    },
  ];

  const filteredLinks = links.filter((link) => link.roles?.includes(roleId));

  // Only used for parent items (items with children). Items with an href are
  // rendered as <Link> so the browser offers "Open link in new tab" on
  // right-click and supports Ctrl/Cmd+click and middle-click.
  const handleItemClick = (link: any, index: number) => {
    if (!sidebarOpen && link.children) {
      if (setSidebarOpen) {
        setSidebarOpen(true);
        setTimeout(() => {
          setExpandedItems((prev) =>
            prev.includes(index) ? prev : [...prev, index],
          );
        }, 150);
      }
      return;
    }

    if (link.children) {
      setExpandedItems((prev) =>
        prev.includes(index)
          ? prev.filter((item) => item !== index)
          : [...prev, index],
      );
    }
  };

  const toggleSidebar = () => {
    if (setSidebarOpen && typeof setSidebarOpen === "function") {
      setSidebarOpen(!sidebarOpen);
    } else {
      console.warn("Sidebar: setSidebarOpen prop missing.");
    }
  };

  useEffect(() => {
    if (!sidebarOpen) {
      setExpandedItems([]);
    }
  }, [sidebarOpen]);

  useEffect(() => {
    const activeParentIndex = filteredLinks.findIndex(
      (link) =>
        link.children &&
        link.children.some((child: any) => child.href === pathname),
    );
    if (
      activeParentIndex !== -1 &&
      !expandedItems.includes(activeParentIndex) &&
      sidebarOpen
    ) {
      setExpandedItems((prev) => [...prev, activeParentIndex]);
    }
  }, [pathname, filteredLinks, expandedItems, sidebarOpen]);

  return (
    <aside
      className={`
        fixed top-0 left-0 z-[99999]! h-screen
        bg-[#0B286E] dark:bg-[#00072D]
        flex flex-col shrink-0 shadow-xl 
        transition-all duration-300 ease-in-out
        ${sidebarOpen ? "w-64" : "w-15"}
      `}
    >
      <div
        className={`
    h-15 flex items-center
    transition-all duration-300
    ${sidebarOpen ? "px-6 justify-center" : "px-2 justify-center"}
  `}
      >
        <div
          className={`
      relative transition-all duration-300
      ${sidebarOpen ? "h-10 w-32" : "h-8 w-14"}
    `}
        >
          <Image
            src={logoDark}
            alt="KPMG"
            fill
            priority
            className="object-contain"
          />
        </div>
      </div>

      <nav className="flex-1 px-2 py-8 space-y-2 overflow-visible">
        {filteredLinks.map((link, index) => {
          const isActive =
            link.href === pathname ||
            (link.children &&
              link.children.some((child: any) => child.href === pathname));
          const showMainMenuHeader = index === 0;
          const showWorkflowsHeader = index === 3;

          const navItemClassName = `
                    flex items-center w-full cursor-pointer
                    ${sidebarOpen ? "px-4 py-3.5" : "px-3 py-3 justify-center"}
                    rounded-xl relative transition-all duration-200
                    ${
                      isActive
                        ? "bg-white/10 text-white shadow-inner border border-white/5 backdrop-blur-sm"
                        : "text-slate-400 hover:text-white hover:bg-white/10"
                    }
                  `;

          const navItemContent = (
            <>
              {isActive && (
                <div className="absolute left-0 top-0 bottom-0 w-1 bg-blue-500 rounded-l-xl"></div>
              )}

              <span
                className={`
                    text-lg flex-shrink-0 transition-colors
                    ${isActive ? "text-blue-400" : "text-slate-400 group-hover:text-white"}
                  `}
              >
                {link.icon}
              </span>

              {sidebarOpen && (
                <span
                  className={`ml-3 text-sm tracking-wide ${isActive ? "font-bold" : "font-medium"}`}
                >
                  {link.name}
                </span>
              )}

              {sidebarOpen && link.children && (
                <ChevronRight
                  className={`
                        ml-auto w-3 h-3 text-slate-500 transition-transform duration-200
                        ${expandedItems.includes(index) ? "rotate-90" : ""}
                      `}
                />
              )}
            </>
          );

          const NavItem =
            link.href && !link.children ? (
              <Link href={link.href} className={navItemClassName}>
                {navItemContent}
              </Link>
            ) : (
              <button
                type="button"
                onClick={() => handleItemClick(link, index)}
                className={navItemClassName}
              >
                {navItemContent}
              </button>
            );

          return (
            <React.Fragment key={index}>
              {showMainMenuHeader && (
                <p
                  className={`
                            px-2 text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-2 mt-0 transition-opacity duration-200 whitespace-nowrap
                            ${sidebarOpen ? "opacity-100" : "opacity-0 hidden"}
                        `}
                >
                  Main Menu
                </p>
              )}

              {showWorkflowsHeader && (
                <div className={`pt-4 pb-2 mt-2 ${!sidebarOpen && "hidden"}`}>
                  <p
                    className={`
                                px-2 text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-2 transition-opacity duration-200 whitespace-nowrap
                                ${sidebarOpen ? "opacity-100" : "opacity-0 hidden"}
                            `}
                  >
                    Workflows
                  </p>
                </div>
              )}

              <div className="relative group">
                {!sidebarOpen ? (
                  <Tooltip text={link.name}>{NavItem}</Tooltip>
                ) : (
                  NavItem
                )}
              </div>

              {sidebarOpen &&
                link.children &&
                expandedItems.includes(index) && (
                  <div className="mt-1 ml-4 space-y-1 pl-2">
                    {link.children
                      .filter((child: any) => child.roles?.includes(roleId))
                      .map((child: any, childIndex: number) => {
                        const isChildActive = pathname === child.href;
                        return (
                          <Link
                            key={childIndex}
                            href={child.href}
                            className={`
                                    w-full flex items-center px-4 py-2.5 text-[13px] rounded-lg transition-all duration-150 cursor-pointer
                                    ${
                                      isChildActive
                                        ? "text-white bg-white/5 font-medium"
                                        : "text-slate-500 hover:text-white hover:bg-white/10"
                                    }
                                `}
                          >
                            <span className="truncate">{child.name}</span>
                          </Link>
                        );
                      })}
                  </div>
                )}
            </React.Fragment>
          );
        })}
      </nav>

      <div className="px-2 py-3 mt-auto bg-[#0B286E] dark:bg-[#00072D]">
        {!sidebarOpen ? (
          <Tooltip text="Expand Sidebar">
            <button
              onClick={toggleSidebar}
              className="mx-auto h-10 w-10 flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/10 rounded-full border border-slate-700 transition-colors group relative cursor-pointer"
            >
              <ChevronLeft
                className={`w-4 h-4 transition-transform duration-300 ${!sidebarOpen ? "rotate-180" : ""}`}
              />
            </button>
          </Tooltip>
        ) : (
          <button
            onClick={toggleSidebar}
            className="mx-auto h-10 w-10 flex items-center justify-center text-slate-400 hover:text-white hover:bg-white/10 rounded-full border border-slate-700 transition-colors group relative cursor-pointer"
          >
            <ChevronLeft
              className={`w-4 h-4 transition-transform duration-300 ${!sidebarOpen ? "rotate-180" : ""}`}
            />
          </button>
        )}
      </div>
    </aside>
  );
}

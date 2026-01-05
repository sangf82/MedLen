import Link from "next/link";
import { LayoutDashboard, History, Settings, Activity } from "lucide-react";
import { cn } from "@/lib/utils";

export default function Sidebar() {
  return (
    <div className="w-64 bg-surface border-r border-border h-screen flex flex-col">
      <div className="p-6 flex items-center gap-3 border-b border-border">
        <Activity className="w-8 h-8 text-primary" />
        <h1 className="text-xl font-bold bg-gradient-to-r from-primary to-green-400 bg-clip-text text-transparent">
          MedLen AI
        </h1>
      </div>
      
      <nav className="flex-1 p-4 space-y-2">
        <NavItem href="/" icon={LayoutDashboard} label="Dashboard" active />
        <NavItem href="#" icon={History} label="History" />
        <NavItem href="#" icon={Settings} label="Settings" />
      </nav>
      
      <div className="p-4 border-t border-border">
        <div className="flex items-center gap-3 text-sm text-gray-400">
          <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
          System Online
        </div>
      </div>
    </div>
  );
}

function NavItem({ href, icon: Icon, label, active }: any) {
  return (
    <Link 
      href={href}
      className={cn(
        "flex items-center gap-3 px-4 py-3 rounded-lg transition-all duration-200",
        active 
          ? "bg-primary/10 text-primary border border-primary/20" 
          : "text-gray-400 hover:bg-surface-hover hover:text-white"
      )}
    >
      <Icon className="w-5 h-5" />
      <span>{label}</span>
      {active && <div className="ml-auto w-1.5 h-1.5 bg-primary rounded-full" />}
    </Link>
  );
}

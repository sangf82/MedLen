"use client";

import { useEffect, useRef } from "react";
import { Terminal, Copy, Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { motion } from "framer-motion";

interface LogViewerProps {
  logs: string[];
}

export default function LogViewer({ logs }: LogViewerProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [logs]);

  return (
    <div className="bg-[#0f0f0f] border border-border rounded-xl overflow-hidden shadow-2xl flex flex-col h-[400px]">
      <div className="flex items-center justify-between px-4 py-3 bg-[#1a1a1a] border-b border-border">
        <div className="flex items-center gap-2">
           <div className="flex gap-1.5">
             <div className="w-3 h-3 rounded-full bg-red-500/50" />
             <div className="w-3 h-3 rounded-full bg-yellow-500/50" />
             <div className="w-3 h-3 rounded-full bg-green-500/50" />
           </div>
           <div className="h-4 w-[1px] bg-border mx-2"/>
           <Terminal className="w-4 h-4 text-gray-400" />
           <span className="text-xs font-mono text-gray-400">pipeline_logs.sh</span>
        </div>
        
        <div className="flex items-center gap-2 text-xs text-gray-500">
           <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
           Live
        </div>
      </div>
      
      <div 
        ref={scrollRef}
        className="flex-1 p-4 overflow-y-auto font-mono text-xs md:text-sm space-y-1 scrollbar-thin scrollbar-thumb-border scrollbar-track-transparent"
      >
        {logs.length === 0 ? (
          <div className="text-gray-600 italic">Waiting for process to start...</div>
        ) : (
          logs.map((log, i) => (
            <motion.div 
              key={i}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.1 }}
              className={cn(
                "break-words whitespace-pre-wrap",
                log.includes("[FAIL]") || log.includes("[ERR]") ? "text-red-400" :
                log.includes("[WARN]") ? "text-yellow-400" :
                log.includes("[INFO]") ? "text-blue-400" :
                log.includes("[STEP]") ? "text-primary font-bold" :
                log.includes("[DONE]") ? "text-green-400 font-bold" :
                "text-gray-300"
              )}
            >
              <span className="text-gray-600 mr-2 select-none">${` `}</span>
              {log}
            </motion.div>
          ))
        )}
      </div>
    </div>
  );
}

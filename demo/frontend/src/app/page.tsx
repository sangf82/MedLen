"use client";

import { useState, useEffect, useRef } from "react";
import { UploadCloud, Sparkles, Loader2, Check } from "lucide-react";
import FileUpload from "@/components/FileUpload";
import LogViewer from "@/components/LogViewer";
import ResultPanel from "@/components/ResultPanel";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "@/lib/utils";

export default function Home() {
  const [logs, setLogs] = useState<string[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [resultFilename, setResultFilename] = useState<string | null>(null);
  const [currentFile, setCurrentFile] = useState<string | null>(null);
  
  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket("ws://localhost:8000/ws/logs");

    ws.onmessage = (event) => {
      setLogs((prev) => [...prev, event.data]);
    };

    return () => {
      ws.close();
    };
  }, []);

  const handleUpload = async (file: File) => {
    setIsProcessing(true);
    setLogs([]); // Clear logs for new run
    setResultFilename(null);
    setCurrentFile(file.name);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("http://localhost:8000/upload", {
        method: "POST",
        body: formData,
      });
      
      const data = await res.json();
      
      if (res.ok) {
         // Upload successful, now trigger processing
         const processRes = await fetch(`http://localhost:8000/process/${file.name}`, {
             method: "POST"
         });
         
         if (processRes.ok) {
             setLogs(prev => [...prev, "[INFO] Processing started..."]);
         } else {
             setLogs(prev => [...prev, "[ERROR] Failed to start processing"]);
             setIsProcessing(false);
         }
      } else {
        setLogs(prev => [...prev, `[ERROR] Upload failed: ${data.detail}`]);
        setIsProcessing(false);
      }
    } catch (e) {
      setLogs(prev => [...prev, `[ERROR] Connection failed: ${e}`]);
      setIsProcessing(false);
    }
  };

  // Monitor logs and POLL for completion (robust fallback)
  useEffect(() => {
      if (!isProcessing || !currentFile) return;

      // Check logs
      if (logs.some(l => l.includes("[DONE]") || l.includes("completed successfully"))) {
          setIsProcessing(false);
          setResultFilename(currentFile);
          return;
      }

      // Poll for results every 2 seconds
      const interval = setInterval(async () => {
          try {
              const res = await fetch(`http://localhost:8000/results/${encodeURIComponent(currentFile)}`);
              if (res.ok) {
                  const data = await res.json();
                  if (data.results && data.results.length > 0) {
                      // Results found! Process finished.
                      setIsProcessing(false);
                      setResultFilename(currentFile);
                  }
              }
          } catch (e) {
              // Ignore polling errors
          }
      }, 2000);

      return () => clearInterval(interval);
  }, [logs, isProcessing, currentFile]);

  return (
    <div className="flex flex-col h-screen bg-background text-foreground overflow-hidden font-sans">
      {/* 1. Top Bar */}
      <header className="h-12 border-b border-border bg-[#0a0a0a] flex items-center justify-between px-4 shrink-0">
         <div className="flex items-center gap-3">
             <div className="w-6 h-6 bg-primary rounded-md flex items-center justify-center">
                 <Sparkles className="w-4 h-4 text-black" />
             </div>
             <h1 className="font-semibold text-sm tracking-wide">MedLen <span className="text-gray-500 font-normal">Playground</span></h1>
         </div>
         <div className="flex items-center gap-4 text-xs">
             <div className="px-2 py-1 bg-surface rounded border border-border text-gray-400">
                 Model: Chandra-GGUF (v1.2)
             </div>
         </div>
      </header>

      {/* 2. Main Split View */}
      <div className="flex-1 flex overflow-hidden">
        
        {/* Left Panel: Input / File Viewer */}
        <div className="flex-1 border-r border-border bg-[#050505] flex flex-col min-w-0 relative">
             <div className="h-10 border-b border-border bg-[#0a0a0a] flex items-center px-4 justify-between shrink-0 z-10">
                 <span className="text-xs font-medium text-gray-400">Input Document</span>
                 {resultFilename && (
                     <button 
                        onClick={() => {
                            setResultFilename(null);
                            setLogs([]);
                            setIsProcessing(false);
                            // Force reload - crude but effective for demo
                            window.location.reload(); 
                        }}
                        className="text-[10px] text-red-400 hover:text-red-300 transition-colors"
                     >
                        Clear
                     </button>
                 )}
             </div>
             
             <div className="flex-1 relative overflow-hidden bg-dots-pattern">
                 <FileUpload 
                    onUpload={handleUpload} 
                    isProcessing={isProcessing} 
                    className="h-full w-full" 
                 />
             </div>
        </div>

        {/* Right Panel: Results / Processing Status */}
        <div className="flex-1 flex flex-col min-w-0 bg-[#0a0a0a] relative">
             {isProcessing ? (
                 <div className="absolute inset-0 flex flex-col items-center justify-center p-8 bg-surface/50 backdrop-blur-sm z-20">
                     <div className="w-full max-w-sm space-y-6">
                         
                         {/* Steps Checklist */}
                         <div className="space-y-4">
                             <ProcessingStep 
                                label="Uploading Document" 
                                status={logs.length > 0 ? "completed" : "active"} 
                             />
                             <ProcessingStep 
                                label="Preprocessing Image" 
                                status={logs.some(l => l.includes("Phase 2")) ? "completed" : logs.length > 0 ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="OCR Analysis" 
                                status={logs.some(l => l.includes("Phase 3")) ? "completed" : logs.some(l => l.includes("Phase 2")) ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="Extracting Data" 
                                status={logs.some(l => l.includes("Phase 5")) ? "completed" : logs.some(l => l.includes("Phase 3")) ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="Structuring JSON" 
                                status={resultFilename ? "completed" : logs.some(l => l.includes("Phase 5")) ? "active" : "pending"} 
                             />
                         </div>

                         {resultFilename && (
                             <motion.div 
                                initial={{ opacity: 0, y: 10 }}
                                animate={{ opacity: 1, y: 0 }}
                                className="text-center text-green-400 text-sm font-medium"
                             >
                                Processing Complete!
                             </motion.div>
                         )}
                     </div>
                 </div>
             ) : resultFilename ? (
                 <ResultPanel filename={resultFilename} className="h-full border-none rounded-none shadow-none" />
             ) : (
                 <div className="flex-1 flex flex-col items-center justify-center text-gray-800 dark:text-gray-700 select-none">
                     <div className="w-16 h-16 rounded-full bg-surface border border-border flex items-center justify-center mb-4">
                        <Sparkles className="w-6 h-6 text-gray-600" />
                     </div>
                     <p className="text-sm font-medium">Extraction results will appear here</p>
                 </div>
             )}
        </div>

      </div>

      {/* 3. Bottom Status Bar */}
      <footer className="h-8 border-t border-border bg-[#050505] flex items-center px-4 gap-6 shrink-0 text-[10px] font-mono tracking-tight text-gray-500">
           <div className="flex items-center gap-2">
               <div className={`w-1.5 h-1.5 rounded-full ${isProcessing ? 'bg-yellow-500 animate-pulse' : resultFilename ? 'bg-green-500' : 'bg-gray-700'}`} />
               <span className="uppercase">
                   {isProcessing ? "Processing" : resultFilename ? "Ready" : "Idle"}
               </span>
           </div>
           
           <div className="hidden md:flex ml-auto text-gray-600 truncate max-w-[400px]">
               {logs.length > 0 ? logs[logs.length - 1].replace(/\[.*?\]/g, "").trim() : "System Ready"}
           </div>
      </footer>
    </div>
  );
}

function ProcessingStep({ label, status }: { label: string; status: "pending" | "active" | "completed" }) {
    return (
        <div className="flex items-center gap-4">
            <div className="relative flex items-center justify-center w-6 h-6">
                {status === "completed" && (
                    <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }} className="bg-primary rounded-full p-1">
                        <Check className="w-3 h-3 text-black" strokeWidth={3} />
                    </motion.div>
                )}
                {status === "active" && (
                    <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                )}
                {status === "pending" && (
                    <div className="w-5 h-5 border-2 border-gray-700 rounded-full" />
                )}
            </div>
            <span className={cn(
                "text-sm font-medium transition-colors",
                status === "active" ? "text-white" : status === "completed" ? "text-gray-300" : "text-gray-600"
            )}>
                {label}
            </span>
        </div>
    );
}

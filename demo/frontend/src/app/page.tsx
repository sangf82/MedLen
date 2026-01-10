"use client";

import { useState, useEffect, useRef } from "react";
import { UploadCloud, Sparkles, Loader2, Check, CheckCircle } from "lucide-react";
import FileUpload from "@/components/FileUpload";
import ResultPanel from "@/components/ResultPanel";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "@/lib/utils";

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || "https://medlen-be.botnow.online";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "wss://medlen-be.botnow.online";

export default function Home() {
  const [logs, setLogs] = useState<string[]>([]);
  const logEndRef = useRef<HTMLPreElement>(null);
  
  // Auto-scroll logs
  useEffect(() => {
    if (logEndRef.current) {
        logEndRef.current.scrollTop = logEndRef.current.scrollHeight;
    }
  }, [logs]);

  const [isProcessing, setIsProcessing] = useState(false);
  const [resultFilename, setResultFilename] = useState<string | null>(null);
  const [currentFile, setCurrentFile] = useState<string | null>(null);
  const [deidUrl, setDeidUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isMobile, setIsMobile] = useState(false);
  const [processingStep, setProcessingStep] = useState<{step: number; phase: string; deid_ready: boolean}>({step: 0, phase: "pending", deid_ready: false});
  const currentFileRef = useRef<string | null>(null);

  useEffect(() => {
    currentFileRef.current = currentFile;
  }, [currentFile]);

  // Detect mobile
  useEffect(() => {
    const checkMobile = () => setIsMobile(window.innerWidth < 1024);
    checkMobile();
    window.addEventListener("resize", checkMobile);
    return () => window.removeEventListener("resize", checkMobile);
  }, []);

  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket(`${WS_URL}/ws/logs`);

    ws.onmessage = (event) => {
      setLogs((prev) => [...prev, event.data]);

      // Immediate update for De-ID image via WebSocket
      if (typeof event.data === 'string') {
          // Detect De-ID Image
          if (event.data.includes("Saved de-identified image")) {
              const file = currentFileRef.current;
              if (file) {
                  console.log("[Page] WebSocket detected De-ID ready for:", file);
                  const baseName = file.replace(/\.[^/.]+$/, "");
                  const deidFilename = `${baseName}_deid.jpg`;
                  setDeidUrl((prev) => prev || `${BACKEND_URL}/mid_img/${deidFilename}?t=${Date.now()}`);
              }
          }
          
          // Detect Progress Phase for immediate UI update
          const phaseMatch = event.data.match(/Phase (\d+)/);
          if (phaseMatch) {
              const step = parseInt(phaseMatch[1]);
              setProcessingStep(prev => ({
                  ...prev,
                  step: step,
                  // Map simple phases if needed, mostly for debug/logging
                  phase: step === 3 ? "deid" : step === 4 ? "ocr" : prev.phase
              }));
          }
      }
    };

    return () => {
      ws.close();
    };
  }, []);

  const handleUpload = async (file: File) => {
    setIsProcessing(true);
    setLogs([]); // Clear logs for new run
    setResultFilename(null);
    setDeidUrl(null);
    setError(null);
    setCurrentFile(file.name);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(`${BACKEND_URL}/upload`, {
        method: "POST",
        body: formData,
      });
      
      const data = await res.json();
      
      if (res.ok) {
         const safeFilename = data.filename;
         setCurrentFile(safeFilename);

         const processRes = await fetch(`${BACKEND_URL}/process/${safeFilename}`, {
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

  // Error detection from logs (separate from polling)
  useEffect(() => {
      if (!isProcessing) return;
      const failLog = logs.find(l => l.includes("[FAIL]") || l.includes("[ERROR]"));
      if (failLog) {
          setIsProcessing(false);
          setError(failLog.replace(/\[FAIL\]|\[ERROR\]/g, "").trim());
      }
  }, [logs, isProcessing]);

  // Polling logic - polls /status every 1 second for real-time updates
  // Polling logic - polls /status every 1 second for real-time updates
  useEffect(() => {
      // Safety check: if processing but no file, reset
      if (isProcessing && !currentFile) {
          console.warn("[Page] Processing state active but no file. Resetting.");
          setIsProcessing(false);
          return;
      }

      if (!isProcessing || !currentFile) return;

      const targetFile = currentFile;
      console.log(`[Page] Polling started for: ${targetFile}`);

      const interval = setInterval(async () => {
          try {
              const baseName = targetFile.replace(/\.[^/.]+$/, "");
              const deidFilename = `${baseName}_deid.jpg`;
              
              // Get status from backend (includes step info)
              const statusRes = await fetch(`${BACKEND_URL}/status/${encodeURIComponent(targetFile)}`);
              if (statusRes.ok) {
                  const statusData = await statusRes.json();
                  
                  // Update processing step for UI animation
                  if (statusData.step !== undefined) {
                      setProcessingStep({
                          step: statusData.step,
                          phase: statusData.phase || "pending",
                          deid_ready: statusData.deid_ready || false
                      });
                  }
                  
                  // Set deid image URL when ready
                  if (statusData.deid_ready) {
                      setDeidUrl((prev) => prev || `${BACKEND_URL}/mid_img/${deidFilename}?t=${Date.now()}`);
                  }
                  
                  // Check if completed or failed
                  if (statusData.status === "completed") {
                      console.log(`[Page] Processing COMPLETED for ${targetFile}`);
                      setDeidUrl((prev) => prev || `${BACKEND_URL}/mid_img/${deidFilename}?t=${Date.now()}`);
                      setResultFilename(targetFile); // Ensure valid file is passed to results
                      setIsProcessing(false);
                      setProcessingStep({step: 7, phase: "completed", deid_ready: true});
                      clearInterval(interval);
                      return;
                  }
                  
                  if (statusData.status === "failed") {
                      console.error(`[Page] Processing FAILED for ${targetFile}: ${statusData.error}`);
                      setError(statusData.error || "Processing failed");
                      setIsProcessing(false);
                      clearInterval(interval);
                      return;
                  }
              }
          } catch (e) {
              console.log("Polling error:", e);
          }
      }, 500); // Poll every 500ms for faster feedback

      return () => clearInterval(interval);
  }, [isProcessing, currentFile]); // Only depend on these two

  const [leftWidth, setLeftWidth] = useState(50);
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
        if (!isDragging) return;
        const newWidth = (e.clientX / window.innerWidth) * 100;
        if (newWidth > 20 && newWidth < 80) setLeftWidth(newWidth);
    };
    const handleMouseUp = () => setIsDragging(false);
    if (isDragging) {
        document.addEventListener('mousemove', handleMouseMove);
        document.addEventListener('mouseup', handleMouseUp);
    }
    return () => {
        document.removeEventListener('mousemove', handleMouseMove);
        document.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDragging]);

  return (
    <div className="flex flex-col h-screen bg-background text-foreground overflow-hidden font-sans">
      <header className="h-14 border-b border-border bg-[#0a0a0a] flex items-center justify-between px-4 shrink-0">
         <div className="flex items-center gap-3">
             <div className="w-8 h-8 bg-primary rounded-md flex items-center justify-center shadow-[0_0_15px_rgba(var(--primary-rgb),0.3)]">
                 <Sparkles className="w-5 h-5 text-black" />
             </div>
             <h1 className="font-bold text-lg lg:text-xl tracking-tight">MedLen <span className="hidden sm:inline text-gray-600 font-normal">Playground</span></h1>
         </div>
         <div className="flex items-center gap-3">
             <div className="px-3 py-1 bg-[#111] rounded-full border border-border text-[10px] lg:text-xs text-gray-500 font-mono">
                 Chandra-GGUF v1.2
             </div>
         </div>
      </header>

      <div className="flex-1 flex flex-col lg:flex-row overflow-y-auto lg:overflow-hidden relative">
         {error && (
             <div className="absolute top-0 left-0 right-0 z-[60] bg-red-600 text-white text-[10px] lg:text-xs font-bold px-4 py-2 flex items-center justify-between shadow-lg">
                 <span>⚠ ERROR: {error}</span>
                 <button onClick={() => setError(null)} className="opacity-70 hover:opacity-100 font-bold ml-4">✕</button>
             </div>
         )}
        
        <div 
            style={{ width: isMobile ? '100%' : `${leftWidth}%` }}
            className="border-b lg:border-r lg:border-b-0 border-border bg-[#050505] flex flex-col min-w-0 relative shrink-0"
        >
             <div className="h-[52px] border-b border-border bg-[#0a0a0a] flex items-center px-4 justify-between shrink-0 z-10">
                 <span className="text-[10px] uppercase tracking-widest font-bold text-gray-500">Input Document</span>
                 {resultFilename && (
                     <button 
                        onClick={() => window.location.reload()}
                        className="text-[10px] font-bold text-red-500/70 hover:text-red-500 transition-colors uppercase tracking-wider"
                     >
                        Reset Application
                     </button>
                 )}
             </div>
             <div className="flex-1 relative overflow-hidden bg-dots-pattern flex items-center justify-center">
                   {deidUrl ? (
                       <div className="relative w-full h-full flex items-center justify-center p-4 lg:p-8 bg-[#020202]">
                           <div className={`absolute top-4 left-4 z-20 text-[9px] font-bold px-2 py-1 rounded border backdrop-blur-md shadow-lg flex items-center gap-2 ${isProcessing ? 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30' : 'bg-primary/20 text-primary border-primary/30'}`}>
                              {isProcessing ? (
                                  <><Loader2 className="w-3 h-3 animate-spin" /> PROCESSING</>
                              ) : (
                                  <><CheckCircle className="w-3 h-3" /> DE-IDENTIFIED</>
                              )}
                           </div>
                           <img 
                             src={deidUrl} 
                             alt="De-identified" 
                             className="max-w-full max-h-full w-auto h-auto object-contain shadow-[0_20px_60px_rgba(0,0,0,0.8)] rounded border border-white/5"
                           />
                       </div>
                   ) : isProcessing ? (
                       <div className="flex flex-col items-center justify-center text-gray-600 p-8">
                           <Loader2 className="w-12 h-12 animate-spin text-primary/50 mb-4" />
                           <p className="text-xs text-gray-500">Preparing de-identified preview...</p>
                       </div>
                   ) : (
                       <div className="w-full h-full p-4 lg:p-12 flex items-center justify-center">
                            <FileUpload 
                                onUpload={handleUpload} 
                                isProcessing={isProcessing} 
                                showPreview={!isProcessing}
                                className="w-full max-w-md aspect-[1.5/1]" 
                            />
                       </div>
                   )}
              </div>
        </div>

        <div
            className="hidden lg:block w-[1px] bg-border hover:bg-primary/50 cursor-col-resize relative z-50 transition-colors flex-none"
            onMouseDown={() => setIsDragging(true)}
        />

        <div className="flex-1 flex flex-col min-w-0 bg-[#0a0a0a] relative min-h-[400px]">
             {isProcessing ? (
                 <div className="absolute inset-0 flex flex-col bg-surface/80 backdrop-blur-xl z-20 overflow-y-auto">
                     <div className="m-auto w-full max-w-md p-8 space-y-6">
                         <div className="space-y-4">
                             <ProcessingStep 
                                label="Uploading Document" 
                                status={processingStep.step >= 1 ? "completed" : "active"} 
                             />
                             <ProcessingStep 
                                label="Preprocessing" 
                                status={processingStep.step >= 3 ? "completed" : processingStep.step >= 2 ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="De-identification" 
                                status={processingStep.step >= 4 ? "completed" : processingStep.step >= 3 ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="OCR Analysis" 
                                status={processingStep.step >= 5 ? "completed" : processingStep.step >= 4 ? "active" : "pending"} 
                             />
                             <ProcessingStep 
                                label="Extracting Data" 
                                status={processingStep.step >= 7 ? "completed" : processingStep.step >= 6 ? "active" : "pending"} 
                             />
                         </div>
                     </div>
                 </div>
             ) : resultFilename ? (
                 <ResultPanel filename={resultFilename} className="h-full border-none rounded-none shadow-none" />
             ) : (
                 <div className="flex-1 flex flex-col items-center justify-center text-gray-700 select-none p-8 text-center">
                      <div className="w-16 h-16 rounded-full bg-[#111] border border-border flex items-center justify-center mb-6">
                         <Sparkles className="w-8 h-8 text-gray-800" />
                      </div>
                      <h3 className="text-sm font-bold text-gray-500 uppercase tracking-widest mb-2">Awaiting Data</h3>
                      <p className="text-xs text-gray-600 max-w-xs leading-relaxed">Uploaded laboratory results will be structured and analyzed by AI here.</p>
                 </div>
             )}
        </div>
      </div>

      <footer className="h-10 border-t border-border bg-[#050505] flex items-center px-4 justify-between shrink-0 text-[10px] font-mono tracking-tighter text-gray-500">
           <div className="flex items-center gap-2">
               <div className={`w-1.5 h-1.5 rounded-full ${isProcessing ? 'bg-yellow-500 animate-pulse' : error ? 'bg-red-500' : resultFilename ? 'bg-green-500' : 'bg-gray-800'}`} />
               <span className="uppercase font-bold">
                   {isProcessing ? "Processing" : error ? "Failed" : resultFilename ? "Ready" : "Standby"}
               </span>
           </div>
           <div className="truncate max-w-md opacity-50 px-4">
               {logs.length > 0 ? logs[logs.length - 1].replace(/\[.*?\]/g, "").trim() : "System ready for input"}
           </div>
           <div className="hidden sm:block">
               MedLen AI Engine v1.0
           </div>
      </footer>
    </div>
  );
}

function ProcessingStep({ label, status }: { label: string; status: "pending" | "active" | "completed" }) {
    return (
        <div className="flex items-center gap-4">
            <div className="relative flex items-center justify-center w-5 h-5 shrink-0">
                {status === "completed" && (
                    <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }} className="bg-primary rounded-full p-1 shadow-[0_0_10px_rgba(var(--primary-rgb),0.5)]">
                        <Check className="w-2.5 h-2.5 text-black" strokeWidth={4} />
                    </motion.div>
                )}
                {status === "active" && (
                    <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                )}
                {status === "pending" && (
                    <div className="w-4 h-4 border border-gray-800 rounded-full" />
                )}
            </div>
            <span className={cn(
                "text-sm font-bold tracking-tight transition-colors",
                status === "active" ? "text-white" : status === "completed" ? "text-gray-400" : "text-gray-700"
            )}>
                {label}
            </span>
        </div>
    );
}

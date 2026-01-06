"use client";

import { useState, useEffect, useCallback } from "react";
import { FileJson, FileText, LayoutTemplate, Download, Copy, Check, ExternalLink, ChevronLeft, ChevronRight, BrainCircuit, RefreshCw, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { motion, AnimatePresence } from "framer-motion";

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || "https://medlen-be.botnow.online";

interface ResultPanelProps {
  filename: string;
  className?: string;
}

interface ResultFile {
    filename: string;
    url: string;
    modified: number;
}

export default function ResultPanel({ filename, className }: ResultPanelProps) {
  const [activeTab, setActiveTab] = useState<"summary" | "json" | "markdown">("summary");
  const [results, setResults] = useState<ResultFile[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [loadingFile, setLoadingFile] = useState(false);
  const [copied, setCopied] = useState(false);
  const [markdownContent, setMarkdownContent] = useState<string>("");
  
  const [aiSummary, setAiSummary] = useState<string | null>(null);
  const [loadingAi, setLoadingAi] = useState(false);

  // Fetch AI Summary
  const fetchAiSummary = useCallback(async (targetFilename: string) => {
      setLoadingAi(true);
      console.log(`[ResultPanel] Requesting AI Summary for: ${targetFilename}`);
      try {
          const res = await fetch(`${BACKEND_URL}/summarize/${encodeURIComponent(targetFilename)}`);
          if (res.ok) {
              const data = await res.json();
              console.log("[ResultPanel] AI Summary received", data);
              if (data.summary) {
                  setAiSummary(data.summary);
              } else if (data.error) {
                  setAiSummary(`AI Summary Error: ${data.error}`);
              }
          } else {
              setAiSummary("Could not connect to AI summarization service.");
          }
      } catch (e) {
          console.error("AI Summary fetch failed", e);
          setAiSummary("Failed to generate AI summary.");
      } finally {
          setLoadingAi(false);
      }
  }, []);

  // Fetch list of results
  useEffect(() => {
    async function fetchResultList() {
        setLoading(true);
        console.log(`[ResultPanel] Fetching results for: ${filename}`);
        try {
            const res = await fetch(`${BACKEND_URL}/results/${encodeURIComponent(filename)}`);
            if (res.ok) {
                const json = await res.json();
                console.log("[ResultPanel] Results found:", json.results);
                setResults(json.results || []);
                if (json.results && json.results.length > 0) {
                    setCurrentPage(1);
                }
            } else {
                console.error("[ResultPanel] Failed to fetch results", res.status);
            }
        } catch(e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    }
    fetchResultList();
  }, [filename]);

  // Derived selected file
  const selectedFile = results[currentPage - 1] || null;

  // Fetch data for selected file
  useEffect(() => {
    if (!selectedFile) return;
    
    async function fetchData() {
      setLoadingFile(true);
      setAiSummary(null); 
      console.log(`[ResultPanel] Loading file data: ${selectedFile.url}`);
      try {
        const res = await fetch(`${BACKEND_URL}${selectedFile.url}`);
        if (res.ok) {
           const json = await res.json();
           setData(json);
           // Trigger AI summary after data is loaded
           fetchAiSummary(filename);
        }
      } catch (e) {
        console.error("Failed to fetch file data", e);
      } finally {
        setLoadingFile(false);
      }
    }
    fetchData();
  }, [selectedFile, filename, fetchAiSummary]);

  // Fetch markdown content when tab is active
  useEffect(() => {
     if (activeTab === 'markdown' && selectedFile) {
         async function fetchMarkdown() {
             try {
                 const mdUrl = `${BACKEND_URL}${selectedFile?.url.replace('.json', '.md')}`;
                 const res = await fetch(mdUrl);
                 if (res.ok) {
                     const text = await res.text();
                     setMarkdownContent(text);
                 } else {
                     setMarkdownContent("Markdown file not found.");
                 }
             } catch (e) {
                 console.error("Failed to fetch markdown", e);
                 setMarkdownContent("Error loading markdown.");
             }
         }
         fetchMarkdown();
     }
  }, [activeTab, selectedFile]);
  
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (loading) return (
    <div className="flex-1 flex flex-col items-center justify-center p-8 bg-[#0a0a0a]">
        <Loader2 className="w-8 h-8 text-primary animate-spin mb-4" />
        <p className="text-gray-500 text-xs font-mono uppercase tracking-widest">Searching for structured data...</p>
    </div>
  );
  
  if (results.length === 0) return (
      <div className={cn("p-12 text-center bg-[#070707] rounded-none border-none flex flex-col items-center justify-center h-full", className)}>
          <div className="w-16 h-16 rounded-full bg-[#111] flex items-center justify-center mb-6">
              <FileJson className="w-8 h-8 text-gray-800" />
          </div>
          <h3 className="text-sm font-bold text-gray-400 uppercase tracking-widest mb-2">No structured data found</h3>
          <p className="text-xs text-gray-600 max-w-xs leading-relaxed">
              We couldn't find a JSON output for this file yet. This might happen if the extraction phase skipped any tables.
          </p>
          <div className="mt-8 p-4 bg-yellow-500/5 border border-yellow-500/10 rounded-lg text-left">
              <p className="text-[10px] text-yellow-500/70 font-mono mb-2">DEBUG INFO:</p>
              <code className="text-[9px] text-gray-500 break-all">{BACKEND_URL}/results/{filename}</code>
          </div>
      </div>
  );

  const totalPages = results.length;

  return (
    <div className={cn("bg-surface border-none rounded-none overflow-hidden flex flex-col h-full", className)}>
       <div className="h-[52px] flex items-center justify-between border-b border-border bg-[#0a0a0a] px-4 shrink-0 transition-all">
           
           <div className="flex items-center gap-4">
               <div className="flex bg-[#0f0f0f] p-1 rounded-lg border border-border/50 shrink-0">
                    <button 
                       onClick={() => setActiveTab("summary")}
                       className={cn("p-1.5 rounded-md transition-all", activeTab === "summary" ? "bg-surface text-white shadow" : "text-gray-500 hover:text-white")}
                    >
                       <LayoutTemplate className="w-4 h-4" />
                    </button>
                    <button 
                       onClick={() => setActiveTab("json")}
                       className={cn("p-1.5 rounded-md transition-all", activeTab === "json" ? "bg-surface text-white shadow" : "text-gray-500 hover:text-white")}
                    >
                       <FileJson className="w-4 h-4" />
                    </button>
                    <button 
                       onClick={() => setActiveTab("markdown")}
                       className={cn("p-1.5 rounded-md transition-all", activeTab === "markdown" ? "bg-surface text-white shadow" : "text-gray-500 hover:text-white")}
                    >
                       <FileText className="w-4 h-4" />
                    </button>
               </div>
               
               <div className="hidden sm:block text-[10px] font-mono text-gray-500 uppercase">
                  Page {currentPage} of {totalPages}
               </div>
           </div>

           <div className="flex items-center gap-2">
                 {totalPages > 1 && (
                     <div className="flex items-center gap-1 mr-4 overflow-x-auto no-scrollbar max-w-[120px]">
                         {Array.from({ length: totalPages }).map((_, i) => (
                             <button
                                 key={i + 1}
                                 onClick={() => setCurrentPage(i + 1)}
                                 className={cn(
                                     "w-6 h-6 flex items-center justify-center text-[10px] font-bold rounded-md transition-all shrink-0",
                                     currentPage === i + 1 
                                          ? "bg-primary text-black"
                                          : "hover:bg-surface-hover text-gray-600"
                                 )}
                             >
                                 {i + 1}
                             </button>
                         ))}
                     </div>
                 )}
                 
                 <a 
                   href={`${BACKEND_URL}${selectedFile?.url}`} 
                   target="_blank" 
                   download 
                   className="p-2 hover:bg-surface-hover rounded-md text-gray-500 hover:text-primary transition-all border border-border/50"
                   title="Download Original JSON"
                >
                    <Download className="w-4 h-4" />
                </a>
           </div>
       </div>

       <div className="flex-1 overflow-hidden bg-[#050505] relative">
           {loadingFile && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/50 z-20 backdrop-blur-[1px]">
                     <Loader2 className="animate-spin w-8 h-8 text-primary"/>
                </div>
           )}
           
           <div className="h-full overflow-y-auto p-0 flex flex-col">
                 <div className="flex-1">
                 <AnimatePresence mode="wait">
                        {activeTab === "summary" && data && (
                            <motion.div 
                               key="summary"
                               initial={{ opacity: 0, y: 10 }}
                               animate={{ opacity: 1, y: 0 }}
                               exit={{ opacity: 0, y: -10 }}
                               className="p-4 lg:p-8 max-w-5xl mx-auto space-y-8"
                            >
                                <div className="bg-[#0a0a0a] rounded-xl border border-border overflow-hidden shadow-2xl">
                                   <div className="overflow-x-auto">
                                       <table className="w-full text-xs text-left border-collapse">
                                         <thead>
                                            <tr className="bg-[#111] border-b border-border">
                                                <th className="px-4 py-3 font-bold text-gray-500 uppercase tracking-wider">Parameter</th>
                                                <th className="px-4 py-3 font-bold text-gray-500 uppercase tracking-wider">Result</th>
                                                <th className="px-4 py-3 font-bold text-gray-500 uppercase tracking-wider">Unit</th>
                                                <th className="px-4 py-3 font-bold text-gray-500 uppercase tracking-wider">Ref Range</th>
                                            </tr>
                                         </thead>
                                         <tbody className="divide-y divide-border/50">
                                            {data?.['lab-test']?.map((row: any, i: number) => (
                                                <tr key={i} className="hover:bg-white/[0.02] transition-colors group">
                                                    <td className="px-4 py-3 text-gray-300 font-medium group-hover:text-white">{row.parameter}</td>
                                                    <td className="px-4 py-3 text-primary font-bold">{row.result}</td>
                                                    <td className="px-4 py-3 text-gray-500">{row.unit}</td>
                                                    <td className="px-4 py-3 text-[10px] text-gray-600 font-mono">{row.normal_range}</td>
                                                </tr>
                                            ))}
                                         </tbody>
                                       </table>
                                   </div>
                               </div>

                               {/* AI Insights Panel */}
                               {/* AI Insights Panel */}
                                <div className="bg-[#0a0a0a] border border-border/40 rounded-lg p-6 relative">
                                    <div className="flex items-center justify-between mb-4">
                                        <div className="flex items-center gap-2">
                                            <BrainCircuit className="w-4 h-4 text-primary" />
                                            <h3 className="text-sm font-bold text-gray-200 uppercase tracking-wider">
                                                Summary
                                            </h3>
                                        </div>
                                        {loadingAi && <RefreshCw className="w-3.5 h-3.5 animate-spin text-primary" />}
                                    </div>

                                    <div className="text-gray-400 text-xs lg:text-sm leading-relaxed whitespace-pre-wrap min-h-[60px]">
                                        {loadingAi ? (
                                            <div className="flex flex-col gap-2 opacity-50">
                                                <div className="h-3 bg-primary/10 rounded animate-pulse w-3/4" />
                                                <div className="h-3 bg-primary/10 rounded animate-pulse w-full" />
                                                <div className="h-3 bg-primary/10 rounded animate-pulse w-2/3" />
                                            </div>
                                        ) : aiSummary ? (
                                            aiSummary
                                        ) : (
                                            <div className="py-8 flex flex-col items-center justify-center opacity-40">
                                                <p className="text-xs italic mb-3">No analysis available.</p>
                                                <button 
                                                    onClick={() => fetchAiSummary(filename)}
                                                    className="px-4 py-1.5 bg-primary/10 hover:bg-primary/20 border border-primary/30 rounded-md text-primary text-[10px] font-bold transition-all"
                                                >
                                                    Generate
                                                </button>
                                            </div>
                                        )}
                                    </div>

                                    {!loadingAi && aiSummary && (
                                        <button 
                                            onClick={() => fetchAiSummary(filename)}
                                            className="mt-4 text-[10px] font-bold text-gray-600 hover:text-primary transition-all flex items-center gap-1.5 group/btn uppercase tracking-widest"
                                        >
                                            <RefreshCw className="w-3 h-3 group-hover/btn:rotate-180 transition-transform duration-700" /> 
                                            Refresh
                                        </button>
                                    )}
                               </div>
                               
                            </motion.div>
                        )}
                        
                        {activeTab === "json" && data && (
                            <motion.div 
                               key="json"
                               initial={{ opacity: 0 }}
                               animate={{ opacity: 1 }}
                               className="p-4"
                            >
                                <div className="absolute top-6 right-6 z-10">
                                    <button 
                                        onClick={() => copyToClipboard(JSON.stringify(data, null, 2))}
                                        className="p-2 bg-[#1a1a1a] border border-border rounded-lg hover:text-white text-gray-500 transition-all shadow-xl hover:scale-110 active:scale-95"
                                    >
                                        {copied ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                                    </button>
                                </div>
                                <pre className="font-mono text-[11px] lg:text-xs text-green-500/80 leading-relaxed bg-[#0a0a0a] p-6 rounded-xl border border-border overflow-x-auto whitespace-pre shadow-2xl">
                                    {JSON.stringify(data, null, 2)}
                                </pre>
                            </motion.div>
                        )}
                        
                         {activeTab === "markdown" && selectedFile && (
                            <motion.div 
                               key="md"
                               initial={{ opacity: 0 }}
                               animate={{ opacity: 1 }}
                               className="h-full flex flex-col p-4"
                            >
                                <div className="absolute top-6 right-6 z-10 flex gap-2">
                                    <button 
                                        onClick={() => copyToClipboard(markdownContent)}
                                        className="p-2 bg-[#1a1a1a] border border-border rounded-lg hover:text-white text-gray-500 transition-all shadow-xl hover:scale-110 active:scale-95"
                                        title="Copy Markdown"
                                    >
                                        {copied ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                                    </button>
                                </div>
                                <pre className="font-mono text-[11px] lg:text-xs text-blue-400/80 leading-relaxed bg-[#0a0a0a] p-6 lg:p-8 rounded-xl border border-border h-full overflow-auto whitespace-pre-wrap shadow-2xl">
                                    {markdownContent || "Loading raw extraction markdown..."}
                                </pre>
                            </motion.div>
                        )}
                     </AnimatePresence>
                 </div>
           </div>
       </div>
    </div>
  );
}

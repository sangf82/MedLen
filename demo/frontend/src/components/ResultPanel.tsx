

import { useState, useEffect } from "react";
import { FileJson, FileText, LayoutTemplate, Download, Copy, Check, ExternalLink, ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { motion, AnimatePresence } from "framer-motion";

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

  // Fetch list of results
  useEffect(() => {
    async function fetchResultList() {
        try {
            const res = await fetch(`http://localhost:8000/results/${filename}`);
            if (res.ok) {
                const json = await res.json();
                setResults(json.results || []);
                if (json.results && json.results.length > 0) {
                    setCurrentPage(1);
                }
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
      try {
        const res = await fetch(`http://localhost:8000${selectedFile?.url}`);
        if (res.ok) {
           const json = await res.json();
           setData(json);
        }
      } catch (e) {
        console.error("Failed to fetch file data", e);
      } finally {
        setLoadingFile(false);
      }
    }
    fetchData();
  }, [selectedFile]);
  
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (loading) return <div className="p-8 text-center text-gray-400 animate-pulse">Scanning for results...</div>;
  
  if (results.length === 0) return (
      <div className={cn("p-8 text-center text-gray-400 bg-surface rounded-xl border border-dashed border-border flex flex-col items-center justify-center", className)}>
          <p>No structured data found.</p>
          <p className="text-xs mt-2 text-gray-500">Wait for pipeline to complete.</p>
      </div>
  );

  const totalPages = results.length;

  return (
    <div className={cn("bg-surface border border-border rounded-xl overflow-hidden shadow-lg flex flex-col", className)}>
       {/* Top Navigation Bar with Pagination */}
       <div className="flex items-center justify-between border-b border-border bg-[#1a1a1a] px-4 py-2 shrink-0">
           
           {/* Left: Tab Switcher */}
           <div className="flex bg-[#0f0f0f] p-1 rounded-lg border border-border/50">
                <button 
                   onClick={() => setActiveTab("summary")}
                   className={cn("p-2 rounded-md transition-all", activeTab === "summary" ? "bg-surface text-white shadow" : "text-gray-400 hover:text-white")}
                   title="Smart View"
                >
                   <LayoutTemplate className="w-4 h-4" />
                </button>
                <button 
                   onClick={() => setActiveTab("json")}
                   className={cn("p-2 rounded-md transition-all", activeTab === "json" ? "bg-surface text-white shadow" : "text-gray-400 hover:text-white")}
                   title="JSON View"
                >
                   <FileJson className="w-4 h-4" />
                </button>
                <button 
                   onClick={() => setActiveTab("markdown")}
                   className={cn("p-2 rounded-md transition-all", activeTab === "markdown" ? "bg-surface text-white shadow" : "text-gray-400 hover:text-white")}
                   title="Markdown View"
                >
                   <FileText className="w-4 h-4" />
                </button>
           </div>

           {/* Center: Pagination */}
           {totalPages > 1 && (
               <div className="flex items-center gap-2">
                   <button 
                       onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                       disabled={currentPage === 1}
                       className="px-3 py-1.5 flex items-center gap-1 text-xs font-medium bg-surface border border-border rounded-md hover:bg-surface-hover disabled:opacity-50 disabled:cursor-not-allowed text-gray-300 transition-colors"
                   >
                       <ChevronLeft className="w-3 h-3" /> Previous
                   </button>
                   
                   <div className="flex items-center gap-1">
                       {Array.from({ length: totalPages }).map((_, i) => {
                           const pageNum = i + 1;
                           // Simple logic: always show all if small, otherwise show window. 
                           // For now, assume small number of tables (< 10 usually). 
                           // If many, we might want to collapse. Let's just scroll if too many.
                           return (
                               <button
                                   key={pageNum}
                                   onClick={() => setCurrentPage(pageNum)}
                                   className={cn(
                                       "w-7 h-7 flex items-center justify-center text-xs font-medium rounded-md transition-all",
                                       currentPage === pageNum 
                                            ? "bg-primary text-black font-bold shadow-[0_0_10px_rgba(74,222,128,0.3)]"
                                            : "hover:bg-surface-hover text-gray-500"
                                   )}
                               >
                                   {pageNum}
                               </button>
                           )
                       })}
                   </div>

                   <button 
                       onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                       disabled={currentPage === totalPages}
                       className="px-3 py-1.5 flex items-center gap-1 text-xs font-medium bg-surface border border-border rounded-md hover:bg-surface-hover disabled:opacity-50 disabled:cursor-not-allowed text-gray-300 transition-colors"
                   >
                       Next <ChevronRight className="w-3 h-3" />
                   </button>
               </div>
           )}

           {/* Right: Actions */}
           <div className="flex gap-2">
                 <a 
                   href={`http://localhost:8000${selectedFile?.url}`} 
                   target="_blank" 
                   download 
                   className="p-2 hover:bg-surface-hover rounded-md text-gray-400 hover:text-primary transition-colors border border-transparent hover:border-border"
                   title="Download JSON"
                >
                    <Download className="w-4 h-4" />
                </a>
           </div>
       </div>

       <div className="flex-1 overflow-hidden bg-[#0a0a0a] relative">
           {loadingFile && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/50 z-20 backdrop-blur-[1px]">
                     <div className="animate-spin w-8 h-8 border-2 border-primary border-t-transparent rounded-full"/>
                </div>
           )}
           
           <div className="h-full overflow-y-auto p-0">
                 <AnimatePresence mode="wait">
                        {activeTab === "summary" && data && (
                            <motion.div 
                               key="summary"
                               initial={{ opacity: 0 }}
                               animate={{ opacity: 1 }}
                               exit={{ opacity: 0 }}
                               className="p-6 max-w-4xl mx-auto"
                            >
                               <div className="bg-surface border border-border rounded-lg p-6 mb-8 shadow-sm">
                                  <h3 className="text-xl font-bold text-white mb-2">{data?.test_info?.name || "Medical Report"}</h3>
                                  <div className="flex items-center gap-2 text-sm">
                                      <span className="bg-primary/10 text-primary px-2 py-1 rounded text-xs font-mono uppercase">
                                          {data?.test_info?.type}
                                      </span>
                                      <span className="text-gray-500 text-xs">{selectedFile?.filename}</span>
                                  </div>
                               </div>
                               
                               <div className="border border-border rounded-lg overflow-hidden bg-surface">
                                   <table className="w-full text-sm text-left">
                                     <thead className="text-xs text-gray-400 uppercase bg-[#2a2a2a] border-b border-border">
                                        <tr>
                                            <th className="px-6 py-4 font-semibold tracking-wider">Parameter</th>
                                            <th className="px-6 py-4 font-semibold tracking-wider">Result</th>
                                            <th className="px-6 py-4 font-semibold tracking-wider">Unit</th>
                                            <th className="px-6 py-4 font-semibold tracking-wider text-right">Normal Range</th>
                                        </tr>
                                     </thead>
                                     <tbody className="divide-y divide-border/30">
                                        {data?.measurements?.map((row: any, i: number) => (
                                            <tr key={i} className="hover:bg-white/[0.02] transition-colors group">
                                                <td className="px-6 py-4 font-medium text-gray-200 group-hover:text-white">{row.parameter}</td>
                                                <td className="px-6 py-4 text-primary font-bold">{row.result}</td>
                                                <td className="px-6 py-4 text-gray-500">{row.unit}</td>
                                                <td className="px-6 py-4 text-gray-500 text-right font-mono text-xs">{row.normal_range}</td>
                                            </tr>
                                        ))}
                                     </tbody>
                                   </table>
                               </div>
                            </motion.div>
                        )}
                        
                        {activeTab === "json" && data && (
                            <motion.div 
                               key="json"
                               initial={{ opacity: 0 }}
                               animate={{ opacity: 1 }}
                               exit={{ opacity: 0 }}
                               className="p-4"
                            >
                                <div className="absolute top-16 right-6 z-10">
                                    <button 
                                        onClick={() => copyToClipboard(JSON.stringify(data, null, 2))}
                                        className="p-2 bg-[#2a2a2a] border border-border rounded-md hover:text-white text-gray-400 transition-colors shadow-lg"
                                    >
                                        {copied ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                                    </button>
                                </div>
                                <pre className="font-mono text-xs text-green-400/90 leading-relaxed bg-[#0f0f0f] p-4 rounded-lg border border-border overflow-x-auto">
                                    {JSON.stringify(data, null, 2)}
                                </pre>
                            </motion.div>
                        )}
                        
                         {activeTab === "markdown" && selectedFile && (
                            <motion.div 
                               key="md"
                               initial={{ opacity: 0 }}
                               animate={{ opacity: 1 }}
                               exit={{ opacity: 0 }}
                               className="flex flex-col items-center justify-center h-full p-8 text-center"
                            >
                                <FileText className="w-20 h-20 text-gray-700 mb-6" />
                                <h3 className="text-xl font-semibold text-gray-300 mb-2">Markdown Available</h3>
                                <p className="text-gray-500 mb-8 max-w-sm">
                                    The markdown version of this table is generated and ready for download.
                                </p>
                                <a 
                                   href={`http://localhost:8000${selectedFile.url.replace('.json', '.md')}`} 
                                   target="_blank"
                                   className="flex items-center gap-2 px-6 py-3 bg-primary text-black font-bold rounded-lg hover:bg-primary-hover transition-transform hover:scale-105 shadow-xl shadow-primary/20"
                                >
                                    View Raw Markdown <ExternalLink className="w-4 h-4" />
                                </a>
                            </motion.div>
                        )}
                     </AnimatePresence>
           </div>
       </div>
    </div>
  );
}

function TabButton({ active, onClick, icon: Icon, label }: any) {
    return (
        <button
            onClick={onClick}
            className={cn(
                "flex items-center gap-2 px-4 py-3 text-sm font-medium transition-colors border-b-2",
                active 
                    ? "border-primary text-primary bg-primary/5" 
                    : "border-transparent text-gray-400 hover:text-white hover:bg-white/5"
            )}
        >
            <Icon className="w-4 h-4" />
            {label}
        </button>
    )
}

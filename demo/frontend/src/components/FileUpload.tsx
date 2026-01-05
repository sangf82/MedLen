"use client";

import { useState, useRef, useEffect } from "react";
import { UploadCloud, File as FileIcon, Loader2, CheckCircle, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { motion, AnimatePresence } from "framer-motion";

import Image from "next/image";

interface FileUploadProps {
  onUpload: (file: File) => void;
  isProcessing: boolean;
  className?: string; // Add className
}

export default function FileUpload({ onUpload, isProcessing, className }: FileUploadProps) {
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [isConverting, setIsConverting] = useState(false);

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    e.preventDefault();
    if (e.target.files && e.target.files[0]) {
      handleFile(e.target.files[0]);
    }
  };

  const handleFile = async (file: File) => {
    setSelectedFile(file);
    setIsConverting(true);
    setPreview(null);

    try {
        if (file.type === "image/heic" || file.name.toLowerCase().endsWith(".heic")) {
            // Convert HEIC to PNG for preview AND processing if needed
            const heic2any = (await import("heic2any")).default;
            const blob = await heic2any({
                blob: file,
                toType: "image/png",
            });
            
            const pngBlob = Array.isArray(blob) ? blob[0] : blob;
            const previewUrl = URL.createObjectURL(pngBlob);
            setPreview(previewUrl);
            
            
            // Optional: If you want to upload the converted PNG instead of HEIC:
            // const convertedFile = new File([pngBlob], file.name.replace(/\.heic$/i, ".png"), { type: "image/png" });
            
            // Upload the ORIGINAL file (HEIC) so the backend handles conversion, 
            // and input directory stays clean with original files.
            onUpload(file);
            
        } else if (file.type.startsWith("image/")) {
            const previewUrl = URL.createObjectURL(file);
            setPreview(previewUrl);
            onUpload(file);
        } else {
            // PDF or others
            onUpload(file);
        }
    } catch (e) {
        console.error("Preview generation failed", e);
        // Fallback to original file
        onUpload(file);
    } finally {
        setIsConverting(false);
    }
  };

  // Cleanup object URLs
  useEffect(() => {
    return () => {
        if (preview) URL.revokeObjectURL(preview);
    }
  }, [preview]);

  return (
    <div className={cn("w-full h-full flex flex-col", className)}>
      <AnimatePresence mode="wait">
        {!selectedFile ? (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className={cn(
                "relative flex flex-col items-center justify-center w-full h-full border-2 border-dashed rounded-xl transition-all duration-300 cursor-pointer overflow-hidden group min-h-[200px]",
                dragActive 
                  ? "border-primary bg-primary/5" 
                  : "border-border bg-surface hover:border-primary/50 hover:bg-surface-hover"
              )}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              onClick={() => inputRef.current?.click()}
            >
              <input
                ref={inputRef}
                className="hidden"
                type="file"
                accept="image/*,.pdf,.heic"
                onChange={handleChange}
              />
              
              <div className="flex flex-col items-center gap-4 z-10">
                <div className={cn(
                  "p-4 rounded-full transition-colors duration-300",
                  dragActive ? "bg-primary/20 text-primary" : "bg-surface-hover text-gray-400 group-hover:text-primary group-hover:bg-primary/10"
                )}>
                  <UploadCloud className="w-10 h-10" />
                </div>
                <div className="text-center">
                  <p className="text-lg font-medium text-gray-200">
                    Click to upload or drag and drop
                  </p>
                  <p className="text-sm text-gray-500 mt-1">
                    Supports JPG, PNG, HEIC, TIFF
                  </p>
                </div>
              </div>

              {/* Decorative gradient blob */}
              <div className="absolute -bottom-20 -right-20 w-40 h-40 bg-primary/10 rounded-full blur-3xl opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
            </motion.div>
        ) : (
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              className="bg-surface rounded-xl border border-border p-4 shadow-lg h-full flex flex-col"
            >
              <div className="flex flex-col gap-4">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-center gap-4 flex-1 min-w-0">
                    <div className="p-3 bg-primary/10 rounded-lg text-primary shrink-0">
                        {isConverting ? (
                            <Loader2 className="w-6 h-6 animate-spin" />
                        ) : (
                            <FileIcon className="w-6 h-6" />
                        )}
                    </div>
                    <div className="overflow-hidden">
                      <h3 className="font-semibold text-white truncate">
                        {selectedFile.name.replace(/\.heic$/i, ".png")}
                      </h3>
                      <p className="text-sm text-gray-400">
                        {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {isProcessing ? (
                      <div className="flex items-center gap-2 text-primary bg-primary/10 px-3 py-1.5 rounded-full text-sm font-medium animate-pulse">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Processing...
                      </div>
                    ) : (
                      <button 
                        onClick={() => {
                            setSelectedFile(null);
                            setPreview(null);
                            if (inputRef.current) inputRef.current.value = "";
                        }}
                        className="p-2 hover:bg-surface-hover rounded-full text-gray-400 hover:text-red-400 transition-colors"
                        title="Remove file"
                      >
                        <X className="w-5 h-5" />
                      </button>
                    )}
                  </div>
                </div>

                {preview && (
                    <div className="flex-1 w-full relative rounded-lg overflow-hidden bg-black/50 border border-border mt-4 group min-h-[300px]">
                        <Image 
                           src={preview} 
                           alt="Preview" 
                           fill 
                           className="object-contain" // Use contain to show full document
                           sizes="(max-width: 768px) 100vw, 50vw"
                        />
                    </div>
                )}
              </div>
              
              {/* Progress bar simulation or actual status */}
              {isProcessing && (
                <div className="relative h-1 bg-surface-hover mt-4 rounded-full overflow-hidden">
                    <motion.div 
                        initial={{ width: "0%" }} 
                        animate={{ width: "100%" }} 
                        transition={{ duration: 15, ease: "linear" }} // Approx pipeline time
                        className="absolute h-full bg-primary" 
                    />
                </div>
              )}
            </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

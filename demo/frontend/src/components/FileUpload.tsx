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
  showPreview?: boolean;
}

export default function FileUpload({ onUpload, isProcessing, className, showPreview = true }: FileUploadProps) {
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
        if (file.type === "image/heic" || file.name.toLowerCase().endsWith(".heic") || file.name.toLowerCase().endsWith(".heif")) {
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
    <div className={cn("w-full flex flex-col", className)}>
      <AnimatePresence mode="wait">
        {!selectedFile ? (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className={cn(
                "relative flex flex-col items-center justify-center w-full border-2 border-dashed rounded-xl transition-all duration-300 cursor-pointer overflow-hidden group min-h-[280px]",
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
                accept="image/*,.pdf,.heic,.heif"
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
                    Supports JPG, PNG, HEIC, HEIF, TIFF
                  </p>
                </div>
              </div>

              {/* Decorative gradient blob */}
              <div className="absolute -bottom-20 -right-20 w-40 h-40 bg-primary/10 rounded-full blur-3xl opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
            </motion.div>
        ) : (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="relative w-full h-full flex items-center justify-center bg-transparent"
            >
                {/* Loading Conversion */}
                {isConverting && (
                     <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/50 z-20 gap-2">
                        <Loader2 className="w-8 h-8 animate-spin text-primary" />
                        <span className="text-sm text-gray-300">Converting Preview...</span>
                     </div>
                )}
                
                {/* Image Preview */}
                {preview && showPreview ? (
                    <div className="relative w-full h-full">
                        <Image 
                           src={preview} 
                           alt="Preview" 
                           fill 
                           className="object-contain"
                        />
                    </div>
                ) : (
                    <div className="flex flex-col items-center text-gray-500">
                        {!showPreview ? (
                             <div className="flex flex-col items-center gap-2">
                                <FileIcon className="w-16 h-16 opacity-50 text-yellow-500" />
                                <p className="text-yellow-500 font-medium">Original Image Hidden (Privacy Mode)</p>
                                <p className="text-xs text-gray-600">{selectedFile.name}</p>
                             </div>
                        ) : (
                             <>
                                <FileIcon className="w-12 h-12 mb-2 opacity-50" />
                                <p>{selectedFile.name}</p>
                             </>
                        )}
                    </div>
                )}
            </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

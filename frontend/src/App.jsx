/* QR for Nerds - Frontend (App.jsx)
   Author: Arush Kotta
  Starding Date: October 30, 2025
  Date of Most Recent Update: November 18th, 2025

  Description: This is the React frontend for the 'QR for Nerds' mini project.
               It acts as a visual wrapper for the FastAPI backend.

               Key Fatues:
                - File Management: Handles file uploads via drag-and-drop and file input.
                - API Communication: Sends images to the FastAPI backend and retrieves decoded QR data.
                - State Management: Uses React state to manage file selection, loading states, and results.
                - Responsive UI: Provides a clean and responsive user interface using Tailwind CSS.

                New in v0.1.1:
                - Fixed file upload initiation logic.
                - Added support for decoding image URLs via drag and drop for Chrome and Edge.
                - Implemented structed display for Wi-Fi and vCard QR codes.
                - Added status warning for backend server cold starts.
                - Added download button for regenerated PNG output.
              
          
              Tech Stack:
                - React: For building the user interface.
                - Tailwind: For styling and layout.
*/

import { useState } from "react";
import logo from "./assets/qr-for-nerds-logo.png";

//Defining a React component called App.
export default function App(){
  //================ STATE MANAGEMENT ===============
  //Holds the raw file object selected by the user
  const [selectedFile, setSelectedFile] = useState(null);

  //Holds the URL string if user inputs a URL
  const [selectedUrl, setSelectedUrl] = useState(null);

  //Holds the JSON response from the FastAPI backend
  const [result, setResult] = useState(null);

  //UI Flags for user feedback
  const [isDecoding, setIsDecoding] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  //Base URL for the FastAPI backend (from env or default localhost)
  const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

  //Helper function to extract a direct image URL from search result URLs
  function extractImageURL(url){
    try {
      const u = new URL(url);
      const mediaURL = u.searchParams.get("mediaurl");
      return mediaURL ? decodeURIComponent(mediaURL) : url;
    } catch {
      //If URL parsing fails, returning the original string
      return url;
    }
  }

  //This runs a decode cycle given a File object
  async function decodeFile(file){
    if (!file) return;

    console.log("--- STARTING FILE DECODE ---");
    
    try {
      setIsDecoding(true);
      setResult(null); 

      const formData = new FormData();
      formData.append("file", file);

      console.log("Sending fetch request to:", `${API_BASE_URL}/decode`);
      
      const response = await fetch(`${API_BASE_URL}/decode`, {
        method: "POST",
        body: formData,
      });

      console.log("Server Response Status:", response.status);

      let data = null;
      try {
        data = await response.json();
        console.log("Server Data:", data);
      } catch (jsonErr) {
        console.error("Could not parse JSON:", jsonErr);
        data = null;
      }

      if (!response.ok){
        console.error("Response NOT OK. Error Data:", data);
        setResult (
          data ?? {error: `Server error: ${response.status}`}
        );
        return;
      }

      setResult(data); 
    } catch (err){
      console.error("CRITICAL FETCH ERROR:", err);
      setResult({
        error: "Request failed or server unreachable.",
      });
    } finally {
      setIsDecoding(false); 
      console.log("--- FINISHED FILE DECODE ---");
    }
  }

  //This function runs a decode cycle given an image URL
  async function decodeUrl(imageUrl){
    if (!imageUrl) return;

    try {
      setIsDecoding(true);
      setResult(null); //Clearing old result

      const res = await fetch(`${API_BASE_URL}/decode-url`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({url: imageUrl}),
      });

      let data = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }

      if (!res.ok){
        console.error("decode-url error: ", data);
        setResult(
          data ?? {error: "Server returned an error while decoding URL."}
        );
        return;
      }
      setResult(data); //Storing the result in state
    } catch (err){
      console.error("Failed to decode URL via backend: ", err);
      setResult({
        error: "Could not decode that image URL. Try saving it and dragging from files instead.",
      });
    } finally {
      setIsDecoding(false);
    }
  }


  //============= SHARED FILE HANDLERS =============
  //Single Function to both input and drag & drop
  function handleFile(file){
    if (!file) return;

    setSelectedFile(file); //Storing file
    setSelectedUrl(null); //Clearing URL state
    setResult(null); //Clearing old result
  }


  //================ EVENT HANDLERS ================
  //Functions to handle drag and drop events

  function handleFileInputChange(e){
    const file = e.target.files?.[0];
    handleFile(file)
  }

  function handleDragOver(e){
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  }

  function handleDragLeave(e){
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  }

  function handleDrop(e){
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);

    const dt = e.dataTransfer;
    const {files, items} = dt;

    console.log("FILES ON DROP: ", files);
    console.log("FILES ON DROP: ", items);

    //For Case 1: Dragged from disk
    if (files && files.length > 0){
      const file = files[0];
      console.log("USING FILE FROM dataTransfer.files ", file);
      handleFile(file);
      return;
    }

    //Trying to extract a File from dataTransfer.items
    if (items && items.length > 0){
      const fileItem = Array.from(items).find((item) => item.kind === "file");
      if (fileItem){
        const file = fileItem.getAsFile();
        console.log("USING FILE FROM dataTransfer.items ", file);
        if (file){
          handleFile(file);
          return;
        }
      }
    }

    //Fallback: URL Drop (dragged from a different tab - For Chrome, Edge, etc.)
    const urlItem = items
    ? Array.from(items).find(
      (item) => 
        item.kind === "string" && 
        (
          item.type === "text/uri-list" || 
          item.type === "text/plain" ||
          item.type.includes("url")
        )
      )
      : null;

    if (urlItem){
      urlItem.getAsString((url) => {
        console.log("DROPPED URL: ", url);

        const imageUrl = extractImageURL(url);
        console.log("DROPPED URL (image candidate): ", imageUrl);

        setSelectedUrl(imageUrl);
        setSelectedFile(null); //Clearing file state
        setResult(null); //Clearing old result
      });
      return;
    }

    console.log("NO USEABLE FILE ON URL ON DROP");
  }

  
  //Function to handle the decode button click
  async function handleDecode(){
    if (selectedFile){
      console.log("Button Clicked, Decoding File...");
      await decodeFile(selectedFile);
    } 
    else if (selectedUrl) {
      console.log("Button Clicked, Decoding URL...");
      await decodeUrl(selectedUrl);
    }
    else {
      // This should technically never happen if the button disable logic is working
      console.log("Error: No file or URL selected in state.");
    }
  }

  
  //================ RENDERING ====================
  return (
    //Outer page wrapper
    <div className = "min-h-screen flex flex-col items-center px-4 py-10 bg-neutral-950 text-neutral-100">
      
      {/* HEADER / BRANDING */}
      <header className = "w-full max-w-5xl mb-10">
        <div className = "flex flex-col sm:flex-row sm:items-baseline sm:justify-between">
          <header className = "mb-6 flex items-center gap-3">
            <img
              src = {logo}
              alt = "QR for Nerds Logo"
              className = "h-24 w-24"
            />
            <div>
              <h1 className = "text-3xl font-semibold text-white tracking-tight">
                QR for Nerds
              </h1>
              <p className = "text-sm text-neutral-400 mt-1">
                The QR decoder nobody asked for
              </p>
            </div>
          </header>

          <span className = "text-[10px] text-neutral-500 mt-4 sm:mt-0 bg-neutral-800/50 px-2 py-1 rounded-lg border border-neutral-700/50">
            backend: FastAPI • vision: OpenCV + ZXing
          </span>
        </div>
      </header>

      {/* MAIN CONTENT AREA */}
      <main className = "w-full max-w-5xl grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* LEFT PANEL: Upload / Controls */}
        <section className = "bg-neutral-900 rounded-2xl border border-neutral-800 shadow-xl p-5 flex flex-col">
          <h2 className = "text-lg font-medium text-white mb-4">
            1. Upload QR Image
          </h2>

          {/* Drop zone / file input placeholder */}
          <div
            onDragOver = {handleDragOver}
            onDragLeave = {handleDragLeave}
            onDrop = {handleDrop}
            className = {
              "flex-1 border-2 border-dashed rounded-xl transition-colors flex flex-col items-center justify-center text-center px-4 py-10 " +
              (isDragging
                ? "border-blue-400 bg-neutral-800/80"
                : "border-neutral-700 bg-neutral-800/40 hover:bg-neutral-800/60")
            }
          >
            <div className = "text-neutral-400 text-sm">
              <div className = "text-neutral-200 font-medium mb-1">
                Drag &amp; drop image here
              </div>
              <div className = "text-neutral-500 text-xs">
                .png / .jpg / .jpeg
              </div>
            </div>

            {/* Hidden file input */}
            <input 
              type = "file"
              accept = "image/*"
              id = "fileInput"
              className = "hidden"
              onChange = {handleFileInputChange}
            />

            {/* Styled label that acts like the button */}
            <label
              htmlFor = "fileInput"
              className = "mt-6 inline-block text-xs font-medium bg-neutral-100 text-neutral-900 px-3 py-2 rounded-lg hover:bg-white active:scale-[0.99] transition-all cursor-pointer"
            >
              Browse Files
            </label>

            {/* Show selected file name */}
            {(selectedFile || selectedUrl) && (
              <p className = "text-xs text-neutral-400 mt-3">
                Selected:&nbsp;
                <span className = "text-neutral-200">
                  {selectedFile ? selectedFile.name : "Image URL"}
                </span>
              </p>
            )}
          </div>
          
          {/*Cold Start Warning */}
            <p className="text-xs text-center text-neutral-500 mt-4 px-3 py-2">
                Heads up! The backend server is on a <span className="font-semibold text-yellow-500">free usage tier</span> and may take up to <span className="font-semibold text-yellow-400">5 minutes</span> to spin up from idle. Please be patient after clicking Decode.
            </p>


          {/* Decode button placeholder */}
          <button
            onClick = {handleDecode}
            className = "mt-6 w-full bg-blue-500 text-white text-sm font-semibold py-3 rounded-xl disabled:bg-neutral-700 disabled:text-neutral-400 disabled:cursor-not-allowed shadow-[0_10px_40px_rgba(0,0,0,0.8)] hover:bg-blue-400 active:scale-[0.99] transition-all"
            disabled = {(!selectedFile && !selectedUrl) || isDecoding}
          >
            {isDecoding ? "Decoding..." : "Decode QR"}
          </button>

          {/* tiny helper text */}
          <p className = "text-[10px] text-neutral-500 text-center mt-3">
            What's the meaning of life?
          </p>
        </section>


        {/* RIGHT PANEL: Results */}
        <section className = "bg-neutral-900 rounded-2xl border border-neutral-800 shadow-xl p-5 flex flex-col">
          <h2 className = "text-lg font-medium text-white mb-4">
            2. Result
          </h2>

          {/* Decoded Content */}
          <div className = "mb-6">
            <div className = "text-xs uppercase tracking-wide text-neutral-500 font-semibold mb-2">
              Decoded Content
            </div>
           
            <div className = "bg-neutral-800/50 border border-neutral-700/50 rounded-xl p-4 text-sm text-neutral-200 min-h-[4rem] break-words">
              {/*CASE 1: Nothing decoded yet*/}
              {!result && (
                <span className = "text-neutral-500 text-xs">
                  (nothing yet)
                </span>
              )}

              {/*CASE 2: Got data from backendt*/}
              {result && result.data && (
                <div className = "space-y-3">
                  {/*Formatting for Wifi/vCard*/}
                  {(result.type === "Wi-Fi" && result.wifi_info) || (result.type === "vCard" && result.vcard_info) ? (
                    <dl className = "grid grid-cols-2 gap-x-4 gap-y-2 test-xs">
                      {Object.entries(result.wifi_info || result.vcard_info).map(([key, value]) => (
                        <div key = {key} className = "col-span-2 sm:col-span-1">
                          <dt className = "text-neutral-500 font-medium">{key}</dt>
                          <dd className = "text-neutral-200 font-medium break-words mt-0.5">
                            {String(value).replace(/"/g, '')}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                  <div className = "text-neutral-100 text-sm font-medium">
                    {(result.data.startsWith("http://") || result.data.startsWith("https://")) ? (
                    <a
                      href = {result.data}
                      target = "_blank"
                      rel = "noopener noreferrer"
                      className = "test-blue-400 hover:text-blue-300 underline transition"
                      >
                        {result.data}
                      </a>
                    ) : (
                      result.data
                    )}
                  </div>
                  )}

                  <div className = "text-[10px] text-neutral-500 pt-2 border-t border-neutral-700/50">
                    Type: {result.type || "Unknown"}
                  </div>
                </div>
              )}

              {/*CASE 3: Backend responded but got an error or no QR found*/}
              {result && !result.data && (
                <div className = "text-red-400 text-xs">
                  {result.error || "No QR code found in that image."}
                </div>
              )}
            </div>
          </div>


          {/* Nerd Stats */}
          <div className = "mb-6">
            <div className = "text-xs uppercase tracking-wide text-neutral-500 font-semibold mb-2">
              Nerd Stats
            </div>

            <div className = "grid grid-cols-2 gap-3 text-xs">
              <Stat
                label = "QR Type"
                value = {result?.type || "—"}
              />
              <Stat
                label = "ECC Level"
                value = {result?.error_correction_level || "—"}
              />
              <Stat
                label = "Version"
                value = {result?.version ? `v${result.version}` : "—"}
              />
              <Stat
                label = "Size (modules)"
                value = {result?.size_label || "—"}
              />
            </div>
          </div>

          {/* Download SVG (if available) */}
          {(result?.svg_b64 || result?.regenerated_png_base64) && (
            <div className = "mb-4 flex justify-end gap-3">
              {/* Button 1: Download Regenerated SVG */}
              {result?.svg_b64 && (
                <a
                  href = {`data:image/svg+xml;base64,${result.svg_b64}`}
                  download = "qr-regenerated.svg"
                  className = "inline-flex items-center gap-2 rounded-lg bg-neutral-800 px-3 py-1.5 text-[11px] font-medium text-neutral-100 hover:bg-neutral-700 border border-neutral-700/80 transition"
                >
                  <span className = "inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  <span>Download regenerated SVG</span>
                </a>
              )}
              {/* Button 2: Download Regenerated PNG */}
              {result?.regenerated_png_base64 && (
                <a
                  href = {`data:image/png;base64,${result.regenerated_png_base64}`}
                  download = "qr-regenerated.png"
                  className = "inline-flex items-center gap-2 rounded-lg bg-neutral-800 px-3 py-1.5 text-[11px] font-medium text-neutral-100 hover:bg-neutral-700 border border-neutral-700/80 transition"
                >
                  <span className = "inline-block h-1.5 w-1.5 rounded-full bg-blue-400"/>
                  <span>Download regenerated PNG</span>
                </a>
              )}
            </div>
          )}

          {/* Annotated Preview */}
          <div className = "mb-4">
            <div className = "text-xs uppercase tracking-wide text-neutral-500 font-semibold mb-2">
              Annotated Preview
            </div>

            <div className = "bg-neutral-800/50 border border-neutral-700/50 rounded-xl flex flex-col items-center text-neutral-300 text-[11px] p-4">
              {(
                result &&
                result.qr_crop_base64 &&
                result.qr_crop_base64.length > 20
              ) ? (
                // CASE 1: zoomed-in QR crop (preferred)
                <div className = "w-full flex flex-col items-center">
                  <div className = "rounded-lg border border-neutral-700/70 bg-neutral-900 p-3">
                    <img
                      src = {`data:image/png;base64,${result.qr_crop_base64}`}
                      alt = "QR crop"
                      className = "block max-h-[400px] max-w-full object-contain"
                    />
                  </div>
                  <div className = "text-[10px] text-neutral-600 mt-2">
                    QR region (zoomed)
                  </div>
                </div>
              ) : (
                (
                  result &&
                  result.annotated_image_base64 &&
                  result.annotated_image_base64.length > 20
                ) ? (
                  // CASE 2: full annotated frame fallback
                  <div className = "w-full flex flex-col items-center">
                    <div className = "rounded-lg border border-neutral-700/70 bg-neutral-900 p-3">
                      <img
                        src = {`data:image/png;base64,${result.annotated_image_base64}`}
                        alt = "Annotated QR overlay"
                        className = "block max-h-[400px] max-w-full object-contain"
                      />
                    </div>
                    <div className = "text-[10px] text-neutral-600 mt-2">
                      full frame
                    </div>
                  </div>
                ) : (
                  // CASE 3: nothing yet
                  <span className = "text-neutral-600 py-16">
                    (annotated QR overlay will render here)
                  </span>
                )
              )}
            </div>

          </div>



          <p className = "text-[10px] text-neutral-600 mt-auto pt-4 border-t border-neutral-800">
            QR for Nerds • v0.1.1
          </p>
        </section>

      </main>
    </div>
  );
}

//Reusable component for stat boxes on the right panel.
function Stat({ label, value }){
  return (
    <div className = "bg-neutral-800/40 border border-neutral-700/40 rounded-xl p-3 flex flex-col">
      <span className = "text-[10px] text-neutral-500 uppercase font-medium tracking-wide">
        {label}
      </span>
      <span className = "text-sm text-neutral-200 font-medium leading-tight">
        {value}
      </span>
    </div>
  );
}


import React, { useState } from 'react';
import { Upload, Play, FileText } from 'lucide-react';
import { startAnalysis, AnalysisStartRequest } from '../services/api';

interface JournalUploadSectionProps {
  onAnalysisStart: (sessionId: string) => void;
  isAnalyzing: boolean;
}

const JournalUploadSection: React.FC<JournalUploadSectionProps> = ({ 
  onAnalysisStart, 
  isAnalyzing 
}) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [analysisConfig, setAnalysisConfig] = useState({
    analysis_type: 'both' as 'device_marks' | 'word_marks' | 'both',
    client_device_limit: 100000000,
    client_word_limit: 500000000,
    visual_weight: 0.6,
    text_weight: 0.4
  });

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
      const file = e.dataTransfer.files[0];
      if (file.type === 'application/pdf') {
        setSelectedFile(file);
      }
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      if (file.type === 'application/pdf') {
        setSelectedFile(file);
      }
    }
  };

  const handleStartAnalysis = async () => {
    if (selectedFile) {
      try {
        const request: AnalysisStartRequest = {
          journal_pdf: selectedFile,
          ...analysisConfig
        };
        
        const response = await startAnalysis(request);
        onAnalysisStart(response.session_id);
      } catch (error) {
        console.error('Failed to start analysis:', error);
      }
    }
  };

  return (
    <div className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 p-6 rounded-xl">
      <div className="mb-4">
        <h2 className="text-xl font-poppins font-bold text-black dark:text-white mb-1">Journal Upload</h2>
        <p className="text-sm font-poppins text-gray-500 dark:text-gray-400">
          Upload your journal PDF to start the trademark analysis process.
        </p>
      </div>

      <div className="space-y-4">
        {/* File Upload Area */}
        <div
          className={`relative border-2 border-dashed rounded-xl p-8 text-center transition-all ${
            dragActive
              ? 'border-black dark:border-white bg-gray-50 dark:bg-gray-900'
              : 'border-gray-300 dark:border-gray-700 hover:border-gray-400 dark:hover:border-gray-600'
          }`}
          onDragEnter={handleDrag}
          onDragLeave={handleDrag}
          onDragOver={handleDrag}
          onDrop={handleDrop}
        >
          <input
            type="file"
            accept=".pdf"
            onChange={handleFileChange}
            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
          />
          
          {selectedFile ? (
            <div className="flex items-center justify-center space-x-3">
              <FileText className="w-8 h-8 text-black dark:text-white" />
              <div className="text-left">
                <div className="text-sm font-poppins font-medium text-black dark:text-white">
                  {selectedFile.name}
                </div>
                <div className="text-xs font-poppins text-gray-500 dark:text-gray-400">
                  {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                </div>
              </div>
            </div>
          ) : (
            <div>
              <Upload className="w-12 h-12 text-gray-400 mx-auto mb-4" />
              <div className="text-lg font-poppins font-medium text-black dark:text-white mb-2">
                Upload Journal PDF
              </div>
              <div className="text-sm font-poppins text-gray-500 dark:text-gray-400">
                Drag and drop your journal PDF here, or click to browse
              </div>
            </div>
          )}
        </div>

        {/* Analysis Configuration */}
        {selectedFile && (
          <div className="space-y-4 p-4 bg-gray-50 dark:bg-gray-900 rounded-lg">
            {/* Analysis Type Selection */}
            <div>
              <label className="text-sm font-poppins font-medium text-black dark:text-white mb-2 block">
                Analysis Type
              </label>
              <select
                value={analysisConfig.analysis_type}
                onChange={(e) => setAnalysisConfig(prev => ({ 
                  ...prev, 
                  analysis_type: e.target.value as 'device_marks' | 'word_marks' | 'both'
                }))}
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded bg-white dark:bg-black text-black dark:text-white"
              >
                <option value="both">Both Device & Word Marks</option>
                <option value="device_marks">Device Marks Only</option>
                <option value="word_marks">Word Marks Only</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-poppins font-medium text-black dark:text-white mb-1 block">
                  Device Limit
                </label>
                <input
                  type="number"
                  value={analysisConfig.client_device_limit}
                  onChange={(e) => setAnalysisConfig(prev => ({ ...prev, client_device_limit: parseInt(e.target.value) }))}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded bg-white dark:bg-black text-black dark:text-white"
                />
              </div>
              <div>
                <label className="text-sm font-poppins font-medium text-black dark:text-white mb-1 block">
                  Word Limit
                </label>
                <input
                  type="number"
                  value={analysisConfig.client_word_limit}
                  onChange={(e) => setAnalysisConfig(prev => ({ ...prev, client_word_limit: parseInt(e.target.value) }))}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded bg-white dark:bg-black text-black dark:text-white"
                />
              </div>
              <div>
                <label className="text-sm font-poppins font-medium text-black dark:text-white mb-1 block">
                  Visual Weight
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="1"
                  value={analysisConfig.visual_weight}
                  onChange={(e) => setAnalysisConfig(prev => ({ ...prev, visual_weight: parseFloat(e.target.value) }))}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded bg-white dark:bg-black text-black dark:text-white"
                />
              </div>
              <div>
                <label className="text-sm font-poppins font-medium text-black dark:text-white mb-1 block">
                  Text Weight
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="1"
                  value={analysisConfig.text_weight}
                  onChange={(e) => setAnalysisConfig(prev => ({ ...prev, text_weight: parseFloat(e.target.value) }))}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 rounded bg-white dark:bg-black text-black dark:text-white"
                />
              </div>
            </div>
          </div>
        )}

        {/* Start Analysis Button */}
        <div className="pt-3 border-t border-gray-200 dark:border-gray-800">
          <button
            onClick={handleStartAnalysis}
            disabled={!selectedFile || isAnalyzing}
            className={`flex items-center justify-center space-x-2 px-6 py-3 text-sm font-poppins font-medium transition-all border rounded-xl w-full ${
              !selectedFile || isAnalyzing
                ? 'bg-gray-100 dark:bg-gray-900 text-gray-400 dark:text-gray-500 border-gray-200 dark:border-gray-800 cursor-not-allowed' 
                : 'bg-black dark:bg-white text-white dark:text-black border-black dark:border-white hover:bg-gray-800 dark:hover:bg-gray-200'
            }`}
          >
            <Play className="w-4 h-4" />
            <span>{isAnalyzing ? 'Starting Analysis...' : 'Start Analysis'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};

export default JournalUploadSection;

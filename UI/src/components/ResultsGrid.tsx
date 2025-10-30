import React, { useState, useMemo } from 'react';
import { BatchResult } from '../types/api';
import { Eye, Flag, AlertTriangle, Shield, Download, FlagOff, FileText, ExternalLink, Type, Image } from 'lucide-react';
import ResultDetailModal from './ResultDetailModal';
import ImageZoomModal from './ImageZoomModal';
import JournalViewerModal from './JournalViewerModal';
import { ResultCardSkeleton } from './ui/loading-skeleton';
import { Button } from './ui/button';
import { Checkbox } from './ui/checkbox';
import { Tooltip, TooltipProvider, TooltipTrigger, TooltipContent } from './ui/tooltip';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from './ui/dialog';
import { Popover, PopoverContent, PopoverTrigger } from './ui/popover';
import { Search, Filter } from 'lucide-react';

interface ResultsGridProps {
  batchResults: BatchResult[];
  isLoading?: boolean;
  onExportToReports?: (exportData: any) => void;
  activeTab: 'all' | 'word' | 'device';  // Add this prop
  onTabChange: (tab: 'all' | 'word' | 'device') => void;  // Add this prop
}

interface ProcessedResult {
  id: string;
  logo_name: string;
  logo_path: string;
  text1: string;
  text2: string;
  text_similarity: number;
  vit_similarity: number;
  final_similarity: number;
  infringement_detected: boolean;
  risk_level: string;
  comparison_type: string;
  client_mark: any;
  journal_mark: any;
  client_text_display: string;
  journal_text_display: string;
}

type TabType = 'all' | 'device' | 'word';

const ResultsGrid: React.FC<ResultsGridProps> = ({ 
  batchResults, 
  isLoading = false, 
  onExportToReports,
  activeTab,  // Now controlled by parent
  onTabChange  // Now controlled by parent
}) => {
  const [selectedResult, setSelectedResult] = useState<any>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedItems, setSelectedItems] = useState<Set<string>>(new Set());
  const [isExportDialogOpen, setIsExportDialogOpen] = useState(false);
  const [isExportAllDialogOpen, setIsExportAllDialogOpen] = useState(false);
  const [deflaggedItems, setDeflaggedItems] = useState<Set<string>>(new Set());
  // Remove internal activeTab state - now controlled by parent
  const [classDescriptions, setClassDescriptions] = useState<{[key: string]: boolean}>({});
  const [isImageZoomOpen, setIsImageZoomOpen] = useState(false);
  const [selectedImageZoom, setSelectedImageZoom] = useState<any>(null);
  const [isJournalViewerOpen, setIsJournalViewerOpen] = useState(false);
  const [selectedJournalApp, setSelectedJournalApp] = useState('');

  // Process ALL results from backend data - Results are already filtered by server
  const allResults: ProcessedResult[] = useMemo(() => {
    if (!batchResults || batchResults.length === 0) return [];
    
    console.log('🔍 Processing batch results:', batchResults.length);
    console.log('📊 Sample batch result:', batchResults[0]);
    
    const processedResults: ProcessedResult[] = [];
    
    // Handle the new API structure correctly
    for (const result of batchResults) {
      // Transform the result with proper fallbacks
      const processedResult = {
        id: result.id || `result-${Math.random()}`,
        logo_name: result.logo_name || result.journal_mark?.application_number || 'Unnamed',
        logo_path: result.logo_path || result.journal_mark?.image_path || '',
        text1: result.text1 || result.client_text_display || '',
        text2: result.text2 || result.journal_text_display || '',
        text_similarity: result.text_score || result.text_similarity || 0,
        vit_similarity: result.visual_score || result.vit_similarity || 0,
        final_similarity: result.final_score || result.final_similarity || 0,
        infringement_detected: result.infringement_detected ?? true, // Default to true for filtered results
        risk_level: result.risk_level || 'Unknown',
        comparison_type: result.comparison_type === 'device_mark' ? 'device' : 'word',
        client_mark: result.client_mark || {},
        journal_mark: result.journal_mark || {},
        client_text_display: result.client_text_display || result.text1 || '',
        journal_text_display: result.journal_text_display || result.text2 || ''
      };
      
      console.log('✅ Processed result:', processedResult.id, processedResult.logo_name);
      processedResults.push(processedResult);
    }
    
    return processedResults.sort((a, b) => b.final_similarity - a.final_similarity);
  }, [batchResults]);

  console.log('🎯 Final processed results count:', allResults.length);

  const getRiskLevel = (score: number) => {
    if (score >= 70) return 'High';      // CHANGED: was >= 75
    if (score >= 50) return 'Medium';    // UNCHANGED
    if (score >= 40) return 'Low';       // UNCHANGED  
    return 'No Risk';                    // CHANGED: now < 40 (was < 40)
  };

  const getRiskDisplay = (score: number, isDeflagged: boolean = false) => {
    if (isDeflagged) return { text: 'DEFLAGGED', color: 'bg-gray-500', icon: Shield };
    if (score >= 70) return { text: 'HIGH RISK', color: 'bg-red-500', icon: Flag };              // CHANGED: was >= 90
    if (score >= 50) return { text: 'MEDIUM RISK', color: 'bg-orange-500', icon: AlertTriangle }; // CHANGED: was >= 75
    if (score >= 40) return { text: 'LOW RISK', color: 'bg-yellow-500', icon: Shield };          // CHANGED: was >= 50
    return { text: 'NO RISK', color: 'bg-green-500', icon: Shield };                            // Now < 40
  };

  // Use all results without filtering
  const filteredResults = allResults;

  // Update tab counts to use all results
  const tabCounts = useMemo(() => {
    return {
      all: allResults.length,
      device: allResults.filter(r => r.comparison_type === 'device').length,
      word: allResults.filter(r => r.comparison_type === 'word').length
    };
  }, [allResults]);

  const handleViewDetails = (result: ProcessedResult) => {
    setSelectedResult(result);
    setIsModalOpen(true);
  };

  const handleImageClick = (result: ProcessedResult) => {
    setSelectedImageZoom(result);
    setIsImageZoomOpen(true);
  };

  const handleCheckboxChange = (resultId: string, checked: boolean) => {
    const newSelected = new Set(selectedItems);
    if (checked) {
      newSelected.add(resultId);
    } else {
      newSelected.delete(resultId);
    }
    setSelectedItems(newSelected);
  };

  const handleDeflag = (result: ProcessedResult) => {
    const newDeflagged = new Set(deflaggedItems);
    if (deflaggedItems.has(result.id)) {
      newDeflagged.delete(result.id);
    } else {
      newDeflagged.add(result.id);
    }
    setDeflaggedItems(newDeflagged);
    console.log(`${deflaggedItems.has(result.id) ? 'Re-flagging' : 'Deflagging'} item with id ${result.id}`);
  };

  const toggleClassDescription = (resultId: string) => {
    setClassDescriptions(prev => ({
      ...prev,
      [resultId]: !prev[resultId]
    }));
  };

  const openJournalPage = (applicationNumber: string) => {
    setSelectedJournalApp(applicationNumber);
    setIsJournalViewerOpen(true);
  };

  const exportAllRisks = () => {
    const allRiskItems = filteredResults;
    if (onExportToReports) {
      onExportToReports({
        type: 'auto-export',
        data: allRiskItems,
        exportDate: new Date().toISOString(),
        title: `All Risks Analysis - ${new Date().toLocaleDateString()}`,
        format: 'pdf'
      });
    }
    exportData(allRiskItems, 'All Risks Analysis');
    setIsExportAllDialogOpen(false);
  };

  const exportAllRisksToPDF = async () => {
    const allRiskItems = filteredResults;
    if (onExportToReports) {
      onExportToReports({
        type: 'auto-export',
        data: allRiskItems,
        exportDate: new Date().toISOString(),
        title: `All Risks Analysis - ${new Date().toLocaleDateString()}`,
        format: 'pdf'
      });
    }
    exportData(allRiskItems, 'All Risks Analysis Report');
    setIsExportAllDialogOpen(false);
  };

  const exportAllRisksToExcel = () => {
    const allRiskItems = filteredResults;
    
    const csvContent = [
      'Logo Name,Risk Level,Reference Application Number,Reference Proprietor,Reference Class,Reference DoA,Reference DoU,Reference Class Description,Reference Text,Match Application Number,Match Proprietor,Match Class,Match DoA,Match DoU,Match Class Description,Match Text,Reference Image,Match Image',
      ...allRiskItems.map((item) => [
        item.logo_name,
        deflaggedItems.has(item.id) ? 'DEFLAGGED' : getRiskDisplay(item.final_similarity).text,
        item.client_mark?.application_number || 'N/A',
        `"${item.client_mark?.business_name || 'N/A'}"`,
        item.client_mark?.class || 'N/A',
        item.client_mark?.date_of_app || 'N/A',
        item.client_mark?.status || 'N/A',
        `"${item.client_mark?.class_description || 'N/A'}"`,
        `"${item.client_text_display || item.text1 || 'No text detected'}"`,
        item.journal_mark?.application_number || 'N/A',
        `"${item.journal_mark?.company_name || 'N/A'}"`,
        item.journal_mark?.class || 'N/A',
        item.journal_mark?.application_date || 'N/A',
        item.journal_mark?.journal_date || 'N/A',
        `"${item.journal_mark?.class_description || 'N/A'}"`,
        `"${item.journal_text_display || item.text2 || 'No text detected'}"`,
        item.client_mark?.image_path || 'N/A',
        item.logo_path || 'N/A'
      ].join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'all-risks-analysis-report.csv';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    
    if (onExportToReports) {
      onExportToReports({
        type: 'auto-export',
        data: allRiskItems,
        exportDate: new Date().toISOString(),
        title: `All Risks Analysis - ${new Date().toLocaleDateString()}`,
        format: 'excel'
      });
    }
    
    setIsExportAllDialogOpen(false);
  };

  const exportData = (dataToExport: ProcessedResult[], title: string) => {
    const htmlContent = `
      <!DOCTYPE html>
      <html>
      <head>
        <title>${title}</title>
        <style>
          body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }
          .comparison { border: 1px solid #ccc; margin: 20px 0; padding: 20px; page-break-inside: avoid; }
          .images { display: flex; gap: 20px; margin: 20px 0; justify-content: center; }
          .image-section { flex: 1; text-align: center; max-width: 300px; }
          .image-section img { max-width: 100%; height: auto; border: 1px solid #ddd; }
          .text-display { 
            padding: 20px; 
            border: 2px solid #ddd; 
            background-color: #f9f9f9; 
            font-family: monospace; 
            font-size: 16px; 
            font-weight: bold;
            min-height: 100px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
          }
          .details-table { width: 100%; border-collapse: collapse; margin: 20px 0; }
          .details-table th, .details-table td { border: 1px solid #ddd; padding: 8px; text-align: left; }
          .details-table th { background-color: #f5f5f5; font-weight: bold; }
          .risk { font-weight: bold; margin-bottom: 10px; }
          .risk.high { color: #dc2626; }
          .risk.medium { color: #ea580c; }
          .risk.low { color: #65a30d; }
          h1 { color: #333; border-bottom: 2px solid #333; padding-bottom: 10px; }
          h2 { color: #555; }
        </style>
      </head>
      <body>
        <h1>${title}</h1>
        <p>Generated on: ${new Date().toLocaleDateString()}</p>
        
        ${dataToExport.map((item, index) => `
          <div class="comparison">
            <h2>Comparison ${index + 1}: ${item.logo_name || 'Unnamed'} (${item.comparison_type === 'word' ? 'Word Mark' : 'Device Mark'})</h2>
            ${!deflaggedItems.has(item.id) ? `<div class="risk ${getRiskLevel(item.final_similarity).toLowerCase()}">Risk Level: ${getRiskDisplay(item.final_similarity).text}</div>` : '<div class="risk">Status: DEFLAGGED</div>'}
            
            <div class="images">
              <div class="image-section">
                <h3>Reference ${item.comparison_type === 'word' ? 'Text' : 'Logo'}</h3>
                ${item.comparison_type === 'word' ? 
                  `<div class="text-display">${item.client_text_display || item.text1 || 'No text detected'}</div>` :
                  `<img src="${item.client_mark?.image_path || 'https://via.placeholder.com/300x200?text=Client+Mark'}" alt="Reference Logo" />`
                }
              </div>
              <div class="image-section">
                <h3>Match ${item.comparison_type === 'word' ? 'Text' : 'Logo'}</h3>
                ${item.comparison_type === 'word' ? 
                  `<div class="text-display">${item.journal_text_display || item.text2 || 'No text detected'}</div>` :
                  `<img src="${item.logo_path || 'https://via.placeholder.com/300x200?text=Journal+Mark'}" alt="Match Logo" />`
                }
              </div>
            </div>
            
            <table class="details-table">
              <thead>
                <tr>
                  <th>Detail</th>
                  <th>Reference ${item.comparison_type === 'word' ? 'Text' : 'Logo'}</th>
                  <th>Match ${item.comparison_type === 'word' ? 'Text' : 'Logo'}</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>Application Number</strong></td>
                  <td>${item.client_mark?.application_number || 'N/A'}</td>
                  <td>${item.journal_mark?.application_number || 'N/A'}</td>
                </tr>
                <tr>
                  <td><strong>Proprietor</strong></td>
                  <td>${item.client_mark?.business_name || 'N/A'}</td>
                  <td>${item.journal_mark?.company_name || 'N/A'}</td>
                </tr>
                <tr>
                  <td><strong>Class</strong></td>
                  <td>${item.client_mark?.class || 'N/A'}</td>
                  <td>${item.journal_mark?.class || 'N/A'}</td>
                </tr>
                <tr>
                  <td><strong>Date of Application</strong></td>
                  <td>${item.client_mark?.date_of_app || 'N/A'}</td>
                  <td>${item.journal_mark?.application_date || 'N/A'}</td>
                </tr>
                <tr>
                  <td><strong>Date of Use</strong></td>
                  <td>${item.client_mark?.status || 'N/A'}</td>
                  <td>${item.journal_mark?.journal_date || 'N/A'}</td>
                </tr>
                <tr>
                  <td><strong>Extracted Text</strong></td>
                  <td>${item.client_text_display || item.text1 || 'No text detected'}</td>
                  <td>${item.journal_text_display || item.text2 || 'No text detected'}</td>
                </tr>
              </tbody>
            </table>
          </div>
        `).join('')}
      </body>
      </html>
    `;

    const printWindow = window.open('', '_blank');
    if (printWindow) {
      printWindow.document.write(htmlContent);
      printWindow.document.close();
      printWindow.focus();
      setTimeout(() => {
        printWindow.print();
        printWindow.close();
      }, 250);
    }
  };

  const exportToPDF = async () => {
    const selectedData = filteredResults.filter(result => selectedItems.has(result.id));
    if (onExportToReports) {
      onExportToReports({
        type: 'selected-export',
        data: selectedData,
        exportDate: new Date().toISOString(),
        title: `Selected Analysis - ${new Date().toLocaleDateString()}`,
        format: 'pdf'
      });
    }
    exportData(selectedData, 'Trademark Analysis Report');
    setIsExportDialogOpen(false);
    setSelectedItems(new Set());
  };

  const exportToExcel = () => {
    const selectedData = filteredResults.filter(result => selectedItems.has(result.id));
    
    const csvContent = [
      'Logo Name,Risk Level,Reference Application Number,Reference Proprietor,Reference Class,Reference DoA,Reference DoU,Reference Class Description,Reference Text,Match Application Number,Match Proprietor,Match Class,Match DoA,Match DoU,Match Class Description,Match Text,Reference Image,Match Image',
      ...selectedData.map((item) => [
        item.logo_name,
        deflaggedItems.has(item.id) ? 'DEFLAGGED' : getRiskDisplay(item.final_similarity).text,
        item.client_mark?.application_number || 'N/A',
        `"${item.client_mark?.business_name || 'N/A'}"`,
        item.client_mark?.class || 'N/A',
        item.client_mark?.date_of_app || 'N/A',
        item.client_mark?.status || 'N/A',
        `"${item.client_mark?.class_description || 'N/A'}"`,
        `"${item.client_text_display || item.text1 || 'No text detected'}"`,
        item.journal_mark?.application_number || 'N/A',
        `"${item.journal_mark?.company_name || 'N/A'}"`,
        item.journal_mark?.class || 'N/A',
        item.journal_mark?.application_date || 'N/A',
        item.journal_mark?.journal_date || 'N/A',
        `"${item.journal_mark?.class_description || 'N/A'}"`,
        `"${item.journal_text_display || item.text2 || 'No text detected'}"`,
        item.client_mark?.image_path || 'N/A',
        item.logo_path || 'N/A'
      ].join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'trademark-analysis-report.csv';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    
    if (onExportToReports) {
      onExportToReports({
        type: 'selected-export',
        data: selectedData,
        exportDate: new Date().toISOString(),
        title: `Selected Analysis - ${new Date().toLocaleDateString()}`,
        format: 'excel'
      });
    }
    
    setIsExportDialogOpen(false);
    setSelectedItems(new Set());
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="mb-8">
          <h2 className="text-2xl font-poppins font-bold text-black dark:text-white mb-2">Analysis Results</h2>
          <p className="font-poppins text-gray-500 dark:text-gray-400">Loading results...</p>
        </div>
        
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
          {Array.from({ length: 6 }).map((_, index) => (
            <ResultCardSkeleton key={index} />
          ))}
        </div>
      </div>
    );
  }

  // Empty state
  if (allResults.length === 0) {
    return (
      <div className="bg-white dark:bg-black rounded-xl border border-gray-200 dark:border-gray-800 p-8">
        <div className="text-center py-16">
          <h3 className="text-lg font-medium text-black dark:text-white mb-4 font-poppins">
            No Comparison Results Found
          </h3>
          <p className="text-gray-500 dark:text-gray-400 font-poppins">
            No comparison results were found for the selected filter.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 relative">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-poppins font-bold text-black dark:text-white mb-2">Analysis Results</h2>
          <p className="font-poppins text-gray-500 dark:text-gray-400">
            {filteredResults.filter(r => r.risk_level === 'High').length} potential infringement{filteredResults.filter(r => r.risk_level === 'High').length !== 1 ? 's' : ''} detected
          </p>
        </div>
        
        <div className="flex items-center space-x-3">
          <Dialog open={isExportAllDialogOpen} onOpenChange={setIsExportAllDialogOpen}>
            <DialogTrigger asChild>
              <Button className="bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins">
                <Download className="mr-2 h-4 w-4" />
                Export All Risks
              </Button>
            </DialogTrigger>
            <DialogContent className="bg-white dark:bg-black border-gray-200 dark:border-gray-800">
              <DialogHeader>
                <DialogTitle className="text-black dark:text-white font-poppins">Export Options</DialogTitle>
                <DialogDescription className="text-gray-500 dark:text-gray-400 font-poppins">
                  Choose your preferred export format for all trademark analysis results.
                </DialogDescription>
              </DialogHeader>
              <div className="flex gap-4 mt-4">
                <Button 
                  onClick={exportAllRisksToPDF}
                  className="flex-1 bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins"
                >
                  Export as PDF
                </Button>
                <Button 
                  onClick={exportAllRisksToExcel}
                  className="flex-1 bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins"
                >
                  Export as Excel
                </Button>
              </div>
            </DialogContent>
          </Dialog>
          
          {selectedItems.size > 0 && (
            <Dialog open={isExportDialogOpen} onOpenChange={setIsExportDialogOpen}>
              <DialogTrigger asChild>
                <Button className="bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins">
                  <Download className="mr-2 h-4 w-4" />
                  Export Selected ({selectedItems.size})
                </Button>
              </DialogTrigger>
              <DialogContent className="bg-white dark:bg-black border-gray-200 dark:border-gray-800">
                <DialogHeader>
                  <DialogTitle className="text-black dark:text-white font-poppins">Export Options</DialogTitle>
                  <DialogDescription className="text-gray-500 dark:text-gray-400 font-poppins">
                    Choose your preferred export format for the selected trademark analysis results.
                  </DialogDescription>
                </DialogHeader>
                <div className="flex gap-4 mt-4">
                  <Button 
                    onClick={exportToPDF}
                    className="flex-1 bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins"
                  >
                    Export as PDF
                  </Button>
                  <Button 
                    onClick={exportToExcel}
                    className="flex-1 bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins"
                  >
                    Export as Excel
                  </Button>
                </div>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      {/* Enhanced Navigation Tabs - Full width layout */}
      <div className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-xl p-2">
        <div className="grid grid-cols-3 gap-1">
          <button
            onClick={() => onTabChange('all')}
            className={`px-6 py-4 rounded-lg text-sm font-poppins font-medium transition-colors ${
              activeTab === 'all'
                ? 'bg-black dark:bg-white text-white dark:text-black'
                : 'bg-gray-50 dark:bg-gray-900 text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800'
            }`}
          >
            All Infringements
          </button>
          <button
            onClick={() => onTabChange('device')}
            className={`px-6 py-4 rounded-lg text-sm font-poppins font-medium transition-colors ${
              activeTab === 'device'
                ? 'bg-black dark:bg-white text-white dark:text-black'
                : 'bg-gray-50 dark:bg-gray-900 text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800'
            }`}
          >
            Device Mark Comparison
          </button>
          <button
            onClick={() => onTabChange('word')}
            className={`px-6 py-4 rounded-lg text-sm font-poppins font-medium transition-colors ${
              activeTab === 'word'
                ? 'bg-black dark:bg-white text-white dark:text-black'
                : 'bg-gray-50 dark:bg-gray-900 text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800'
            }`}
          >
            Word Mark Comparison
          </button>
        </div>
      </div>
      
      <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6 relative z-10">
        {filteredResults.map((result, index) => {
          const isDeflagged = deflaggedItems.has(result.id);
          const risk = getRiskDisplay(result.final_similarity, isDeflagged);
          const RiskIcon = risk.icon;
          
          return (
            <div key={result.id} className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-xl p-6 hover:shadow-lg dark:hover:shadow-gray-900/50 transition-all duration-300 group flex flex-col relative z-20">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center space-x-3">
                  <Checkbox
                    checked={selectedItems.has(result.id)}
                    onCheckedChange={(checked) => handleCheckboxChange(result.id, !!checked)}
                    className="border-gray-300 dark:border-gray-600"
                  />
                  {!isDeflagged && (
                    <div className={`flex items-center space-x-2 px-3 py-1 rounded-full ${risk.color}`}>
                      <RiskIcon className="w-3 h-3 text-black" />
                      <span className="text-xs font-poppins font-bold text-black">
                        {risk.text}
                      </span>
                    </div>
                  )}
                  {isDeflagged && (
                    <div className="flex items-center space-x-2 px-3 py-1 rounded-full bg-gray-500">
                      <Shield className="w-3 h-3 text-white" />
                      <span className="text-xs font-poppins font-bold text-white">
                        DEFLAGGED
                      </span>
                    </div>
                  )}
                </div>
                
                {/* ENHANCED: Mark Type Badge with icon on the right side */}
                <div className={`flex items-center space-x-1 px-3 py-1 rounded-full text-xs font-poppins font-medium ${
                  result.comparison_type === 'word' 
                    ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800' 
                    : 'bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800'
                }`}>
                  {result.comparison_type === 'word' ? (
                    <>
                      <Type className="w-3 h-3" />
                      <span>Word Mark</span>
                    </>
                  ) : (
                    <>
                      <Image className="w-3 h-3" />
                      <span>Device Mark</span>
                    </>
                  )}
                </div>
              </div>
              
              <h4 className="text-sm font-poppins font-medium text-black dark:text-white mb-4 truncate">
                {result.client_text_display || result.text1 || result.logo_name || 'Unnamed'}
              </h4>

              {/* UPDATED: Improved image display section with word mark text display */}
              <div className="relative mb-4">
                <div className="grid grid-cols-2 gap-4 h-32">
                  {/* Reference Image Container */}
                  <div 
                    className="relative flex items-center justify-center cursor-pointer hover:opacity-80 transition-opacity bg-gray-50 dark:bg-gray-900 rounded-lg border border-gray-200 dark:border-gray-800 overflow-hidden"
                    onClick={() => handleImageClick(result)}
                  >
                    {/* UPDATED: Show text for word marks, images for device marks */}
                    {result.comparison_type === 'word' ? (
                      // Word Mark: Show extracted text
                      <div className="text-center p-3 max-w-full">
                        <div className="text-xs text-gray-500 dark:text-gray-400 mb-1 font-poppins">Reference</div>
                        <div className="font-mono text-sm text-black dark:text-white break-words leading-tight">
                          {result.client_text_display || result.text1 || 'No text detected'}
                        </div>
                      </div>
                    ) : (
                      // Device Mark: Show image as before
                      result.client_mark?.image_path ? (
                        <img 
                          src={result.client_mark.image_path}
                          alt="Reference"
                          className="max-h-28 max-w-full object-contain p-2"
                          onError={(e) => {
                            (e.target as HTMLImageElement).src = "https://via.placeholder.com/120x120?text=Client+Mark";
                          }}
                        />
                      ) : (
                        <div className="text-xs text-gray-400 dark:text-gray-500 text-center p-2 max-w-full">
                          <div className="font-mono text-xs break-words">
                            {result.client_text_display || result.text1 || 'No Image'}
                          </div>
                        </div>
                      )
                    )}
                  </div>

                  {/* Match Image Container */}
                  <div 
                    className="relative flex items-center justify-center cursor-pointer hover:opacity-80 transition-opacity bg-gray-50 dark:bg-gray-900 rounded-lg border border-gray-200 dark:border-gray-800 overflow-hidden"
                    onClick={() => handleImageClick(result)}
                  >
                    {/* UPDATED: Show text for word marks, images for device marks */}
                    {result.comparison_type === 'word' ? (
                      // Word Mark: Show extracted text
                      <div className="text-center p-3 max-w-full">
                        <div className="text-xs text-gray-500 dark:text-gray-400 mb-1 font-poppins">Match</div>
                        <div className="font-mono text-sm text-black dark:text-white break-words leading-tight">
                          {result.journal_text_display || result.text2 || 'No text detected'}
                        </div>
                      </div>
                    ) : (
                      // Device Mark: Show image as before
                      result.logo_path ? (
                        <img 
                          src={result.logo_path}
                          alt="Match"
                          className="max-h-28 max-w-full object-contain p-2"
                          onError={(e) => {
                            (e.target as HTMLImageElement).src = "https://via.placeholder.com/120x120?text=Journal+Mark";
                          }}
                        />
                      ) : (
                        <div className="text-xs text-gray-400 dark:text-gray-500 text-center p-2 max-w-full">
                          <div className="font-mono text-xs break-words">
                            {result.journal_text_display || result.text2 || 'No Image'}
                          </div>
                        </div>
                      )
                    )}
                  </div>
                </div>

                {/* UPDATED: VS Badge - dynamic text based on mark type */}
                <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 px-3 py-1 bg-white dark:bg-gray-800 rounded-full flex items-center justify-center border-2 border-gray-300 dark:border-gray-600 shadow-lg z-10">
                  <span className="font-bold text-xs text-gray-700 dark:text-gray-300 font-poppins">
                    {result.comparison_type === 'word' ? 'TEXT vs TEXT' : 'VS'}
                  </span>
                </div>
              </div>

              {/* Details in table format */}
              <div className="space-y-4 mb-4 text-xs font-poppins border border-gray-200 dark:border-gray-800 rounded-lg overflow-hidden">
                <table className="w-full">
                  <thead>
                    <tr className="bg-gray-50 dark:bg-gray-900">
                      <th className="text-left p-2 font-medium text-gray-600 dark:text-gray-300">Detail</th>
                      <th className="text-left p-2 font-medium text-gray-600 dark:text-gray-300">Reference</th>
                      <th className="text-left p-2 font-medium text-gray-600 dark:text-gray-300">Match</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">App. Number</td>
                      <td className="p-2 text-black dark:text-white">{result.client_mark?.application_number || result.client_mark?.app_no || 'N/A'}</td>
                      <td className="p-2 text-black dark:text-white">{result.journal_mark?.application_number || 'N/A'}</td>
                    </tr>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">Proprietor</td>
                      <td className="p-2 text-black dark:text-white">{result.client_mark?.business_name || result.client_mark?.prop_name || 'N/A'}</td>
                      <td className="p-2 text-black dark:text-white">{result.journal_mark?.company_name || 'N/A'}</td>
                    </tr>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">Class</td>
                      <td className="p-2 text-black dark:text-white">{result.client_mark?.class || 'N/A'}</td>
                      <td className="p-2 text-black dark:text-white">{result.journal_mark?.class || 'N/A'}</td>
                    </tr>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">DoA</td>
                      <td className="p-2 text-black dark:text-white">{result.client_mark?.date_of_app || 'N/A'}</td>
                      <td className="p-2 text-black dark:text-white">{result.journal_mark?.application_date || 'N/A'}</td>
                    </tr>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">DoU</td>
                      <td className="p-2 text-black dark:text-white">{result.client_mark?.status || result.client_mark?.valid_upto || 'N/A'}</td>
                      <td className="p-2 text-black dark:text-white">{result.journal_mark?.journal_date || 'N/A'}</td>
                    </tr>
                    <tr className="border-t border-gray-200 dark:border-gray-800">
                      <td className="p-2 text-gray-500 dark:text-gray-400">Extracted Text</td>
                      <td className="p-2 text-black dark:text-white font-mono text-xs">
                        {result.client_text_display || result.text1 || <span className="italic text-gray-500">No text detected</span>}
                      </td>
                      <td className="p-2 text-black dark:text-white font-mono text-xs">
                        {result.journal_text_display || result.text2 || <span className="italic text-gray-500">No text detected</span>}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              {/* Class Description Display */}
              {classDescriptions[result.id] && (
                <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-900 rounded-lg border border-gray-200 dark:border-gray-800">
                  <div className="text-xs font-poppins">
                    <div className="mb-2">
                      <span className="font-medium text-gray-600 dark:text-gray-300">Reference Class Description:</span>
                      <p className="text-black dark:text-white mt-1">{result.client_mark?.class_description || 'N/A'}</p>
                    </div>
                    <div>
                      <span className="font-medium text-gray-600 dark:text-gray-300">Match Class Description:</span>
                      <p className="text-black dark:text-white mt-1">{result.journal_mark?.class_description || 'N/A'}</p>
                    </div>
                  </div>
                </div>
              )}

              <div className="mt-auto pt-4 border-t border-gray-200 dark:border-gray-800">
                <TooltipProvider>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center flex-wrap gap-1">
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => toggleClassDescription(result.id)}
                            className="font-poppins text-xs border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-900"
                          >
                            <FileText className="mr-1 w-3 h-3" />
                            {classDescriptions[result.id] ? 'Hide' : 'Show'} Classes
                          </Button>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>{classDescriptions[result.id] ? 'Hide' : 'Show'} class descriptions</p>
                        </TooltipContent>
                      </Tooltip>

                      <Tooltip>
                        <TooltipTrigger asChild>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => openJournalPage(result.journal_mark?.application_number || '')}
                            className="font-poppins text-xs border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-900"
                          >
                            <ExternalLink className="mr-1 w-3 h-3" />
                            View in Journal
                          </Button>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>Open trademark journal page</p>
                        </TooltipContent>
                      </Tooltip>
                      
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <Button 
                            variant="outline" 
                            size="sm" 
                            onClick={() => handleDeflag(result)}
                            className="font-poppins text-xs border border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-900"
                          >
                            <FlagOff className="mr-1 w-3 h-3" />
                            {isDeflagged ? 'Re-flag' : 'Deflag'}
                          </Button>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>{isDeflagged ? 'Mark as infringement' : 'Mark as not infringement'}</p>
                        </TooltipContent>
                      </Tooltip>
                    </div>
                  </div>
                </TooltipProvider>
              </div>
            </div>
          );
        })}
      </div>

      <ResultDetailModal
        result={selectedResult}
        referenceImage={selectedResult?.client_mark?.image_path || ""}
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
      />

      <ImageZoomModal
        isOpen={isImageZoomOpen}
        onClose={() => setIsImageZoomOpen(false)}
        referenceImage={selectedImageZoom?.client_mark?.image_path || ""}
        matchImage={selectedImageZoom?.logo_path || ''}
        referenceName={selectedImageZoom?.client_text_display || ''}
        matchName={selectedImageZoom?.logo_name || ''}
        result={selectedImageZoom}
      />

      <JournalViewerModal
        isOpen={isJournalViewerOpen}
        onClose={() => setIsJournalViewerOpen(false)}
        applicationNumber={selectedJournalApp}
      />
    </div>
  );
};


export default ResultsGrid;


import React, { useState, useEffect, useCallback, useRef } from 'react';
import { AnalysisResponse, BatchResult } from '../types/api';
import AnalysisSummary from './AnalysisSummary';
import ResultsGrid from './ResultsGrid';
import ResultsFilters from './ResultsFilters';
import { Pagination, PaginationContent, PaginationItem, PaginationLink, PaginationNext, PaginationPrevious, PaginationEllipsis } from './ui/pagination';
import { getAnalysisResults, getAnalysisStatus, AnalysisStatus, connectToProgressWebSocket } from '../services/api';

interface AnalysisResultsViewProps {
  analysisResults: AnalysisResponse | null;
  isAnalyzing: boolean;
  onExportToReports?: (exportData: any) => void;
  currentSessionId?: string | null;
  onAnalysisComplete?: () => void;
}

const AnalysisResultsView: React.FC<AnalysisResultsViewProps> = ({ 
  analysisResults, 
  isAnalyzing,
  onExportToReports,
  currentSessionId,
  onAnalysisComplete
}) => {
  const [currentPage, setCurrentPage] = useState(1);
  const [analysisStatus, setAnalysisStatus] = useState<AnalysisStatus | null>(null);
  const [realTimeResults, setRealTimeResults] = useState<AnalysisResponse | null>(null);
  const [isLoadingResults, setIsLoadingResults] = useState(false);
  const [localIsAnalyzing, setLocalIsAnalyzing] = useState(isAnalyzing);
  const [activeTab, setActiveTab] = useState<'all' | 'word' | 'device'>('all');
  
  // Filter states
  const [searchTerm, setSearchTerm] = useState('');
  const [riskFilter, setRiskFilter] = useState('all');
  const [classFilter, setClassFilter] = useState('all');
  // UPDATED: Change to match your requested parameter names
  const [referenceClasses, setReferenceClasses] = useState('');
  const [matchClasses, setMatchClasses] = useState('');
  
  // Error and status states
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [sessionStatus, setSessionStatus] = useState<string>('pending');
  
  // Use refs to prevent recreating functions on every render
  const wsRef = useRef<WebSocket | null>(null);
  const statusIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const hasLoadedResults = useRef(false);
  
  const resultsPerPage = 50;

  // Transform BatchResult to include legacy properties for backward compatibility
  const transformBatchResult = (result: BatchResult | null | undefined): BatchResult => {
    if (!result || typeof result !== 'object') {
      console.warn('Invalid result object:', result);
      return {
        id: `default-${Date.now()}`,
        risk_level: 'No Risk',
        final_score: 0,
        visual_score: 0,
        text_score: 0,
        comparison_type: 'device_mark',
        infringement_detected: false,
        client_mark: {},
        journal_mark: {},
        text1: '',
        text2: '',
        client_text_display: '',
        journal_text_display: '',
        text_details: '',
        visual_details: '',
        final_similarity: 0,
        vit_similarity: 0,
        text_similarity: 0,
        logo_name: '',
        logo_path: ''
      };
    }

    return {
      ...result,
      final_similarity: result.final_score || 0,
      vit_similarity: result.visual_score || 0,
      text_similarity: result.text_score || 0,
      client_text_display: result.client_text_display || result.text1 || '',
      journal_text_display: result.journal_text_display || result.text2 || ''
    };
  };

  // Helper function to check if session can provide results
  const checkSessionStatus = useCallback(async (sessionId: string): Promise<{
    status: string;
    canGetResults: boolean;
    errorMessage?: string;
  }> => {
    try {
      const status = await getAnalysisStatus(sessionId);
      
      return {
        status: status.status,
        canGetResults: status.status === 'completed',
        errorMessage: status.status === 'failed' ? ((status as any).error_message || 'Analysis failed') : undefined
      };
    } catch (error) {
      return {
        status: 'unknown',
        canGetResults: false,
        errorMessage: 'Could not check session status'
      };
    }
  }, []);

  // Updated fetchResults with server-side filtering support including custom class selection
  const fetchResults = useCallback(async (
    page: number = 1, 
    tabFilter: 'all' | 'word' | 'device' = 'all',
    filters?: {
      searchTerm?: string;
      riskFilter?: string;
      classFilter?: string;
      referenceClasses?: string;
      matchClasses?: string;
    }
  ) => {
    if (!currentSessionId || isLoadingResults) {
      return;
    }
    
    setIsLoadingResults(true);
    
    try {
      // First check if session can provide results
      const statusCheck = await checkSessionStatus(currentSessionId);
      setSessionStatus(statusCheck.status);
      
      if (!statusCheck.canGetResults) {
        if (statusCheck.status === 'failed') {
          setAnalysisError(statusCheck.errorMessage || 'Analysis failed');
          setLocalIsAnalyzing(false);
          return;
        } else if (statusCheck.status === 'pending' || statusCheck.status === 'running') {
          console.log('Analysis still in progress, skipping results fetch');
          return;
        }
      }
      
      // Map tab to API parameter
      let comparisonType: 'word' | 'device' | undefined;
      if (tabFilter === 'word') {
        comparisonType = 'word';
      } else if (tabFilter === 'device') {
        comparisonType = 'device';
      }

      // Use current filter states or provided filters
      const currentFilters = filters || {
        searchTerm,
        riskFilter,
        classFilter,
        referenceClasses,
        matchClasses
      };
      
      console.log(`🔍 Fetching results with filters:`, {
        tab: tabFilter,
        page,
        comparisonType,
        ...currentFilters
      });
      
      // Build query parameters for the API
      const queryParams = new URLSearchParams({
        page: page.toString(),
        per_page: resultsPerPage.toString(),
        exclude_no_risk: 'true'
      });

      if (comparisonType) {
        queryParams.append('comparison_type', comparisonType);
      }

      if (currentFilters.riskFilter && currentFilters.riskFilter !== 'all') {
        queryParams.append('risk_level', currentFilters.riskFilter);
      }

      if (currentFilters.searchTerm && currentFilters.searchTerm.trim()) {
        queryParams.append('search_text', currentFilters.searchTerm.trim());
      }

      // FIXED: Class filter handling to match backend expectations
      if (currentFilters.classFilter && currentFilters.classFilter !== 'all') {
        console.log('🔧 Applying class filter:', currentFilters.classFilter);
        
        if (currentFilters.classFilter === 'custom') {
          console.log('🔧 Custom class filter:', {
            referenceClasses: currentFilters.referenceClasses,
            matchClasses: currentFilters.matchClasses
          });
          
          // Add custom class parameters when using custom filter
          if (currentFilters.referenceClasses && currentFilters.referenceClasses.trim()) {
            queryParams.append('reference_classes', currentFilters.referenceClasses.trim());
            console.log('✅ Added reference classes:', currentFilters.referenceClasses.trim());
          }
          if (currentFilters.matchClasses && currentFilters.matchClasses.trim()) {
            queryParams.append('match_classes', currentFilters.matchClasses.trim());
            console.log('✅ Added match classes:', currentFilters.matchClasses.trim());
          }
          
        } else if (currentFilters.classFilter === 'same') {
          // FIXED: Send the exact parameter your backend expects
          queryParams.append('class_filter', 'same');
          console.log('✅ Added same class filter: class_filter=same');
          
        } else {
          // FIXED: Single class number filter
          const classNumber = currentFilters.classFilter;
          queryParams.append('class_filter', classNumber);
          console.log('✅ Added single class filter:', classNumber);
        }
      }

      // Make API call with enhanced logging
      const apiUrl = `${import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'}/api/analysis/${currentSessionId}/results?${queryParams.toString()}`;
      console.log('🔍 API Request Details:', {
        url: apiUrl,
        parameters: Object.fromEntries(queryParams)
      });
      
      const response = await fetch(apiUrl, {
        method: 'GET',
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const responseData = await response.json();
      console.log('✅ API Response:', {
        totalResults: responseData.pagination?.total || 0,
        filteredTotal: responseData.summary?.filtered_total || 0,
        appliedFilters: responseData.applied_filters
      });
      
      // Rest of the response handling remains the same...
      if (!responseData || !Array.isArray(responseData.batch_results)) {
        throw new Error('Invalid response format');
      }
      
      const transformedResults = responseData.batch_results.map(transformBatchResult);
      
      const convertedResponse: AnalysisResponse = {
        session_id: responseData.session_id || currentSessionId,
        total_reference_images: responseData.total_reference_images || 0,
        processed_reference_images: responseData.processed_reference_images || 0,
        total_processing_time: responseData.total_processing_time || 0,
        summary: responseData.summary || {},
        batch_results: transformedResults,
        pagination: responseData.pagination || { page: 1, per_page: resultsPerPage, total_pages: 1, total: 0 },
        applied_filters: responseData.applied_filters
      };
      
      setRealTimeResults(convertedResponse);
      setCurrentPage(page);
      
    } catch (error) {
      console.error('❌ Failed to fetch results:', error);
      setAnalysisError(`Failed to load results: ${error.message}`);
    } finally {
      setIsLoadingResults(false);
    }
  }, [currentSessionId, isLoadingResults, resultsPerPage, checkSessionStatus, searchTerm, riskFilter, classFilter, referenceClasses, matchClasses]);

  // Handle filter changes - reset page and refetch
  const handleFilterChange = useCallback((filterType: string, value: string) => {
    console.log(`🔄 Filter change: ${filterType} = ${value}`);
    
    // Update the appropriate filter state
    switch (filterType) {
      case 'search':
        setSearchTerm(value);
        break;
      case 'risk':
        setRiskFilter(value);
        break;
      case 'class':
        setClassFilter(value);
        // Reset custom class inputs when changing away from custom
        if (value !== 'custom') {
          setReferenceClasses('');
          setMatchClasses('');
        }
        break;
      case 'referenceClasses':
        setReferenceClasses(value);
        break;
      case 'matchClasses':
        setMatchClasses(value);
        break;
    }
    
    // Reset to page 1 when filters change
    setCurrentPage(1);
    
    // Fetch results with new filters if analysis is complete
    if (hasLoadedResults.current && !localIsAnalyzing && !analysisError) {
      // Use setTimeout to ensure state updates are applied
      setTimeout(() => {
        const newFilters = {
          searchTerm: filterType === 'search' ? value : searchTerm,
          riskFilter: filterType === 'risk' ? value : riskFilter,
          classFilter: filterType === 'class' ? value : classFilter,
          referenceClasses: filterType === 'referenceClasses' ? value : (filterType === 'class' && value !== 'custom' ? '' : referenceClasses),
          matchClasses: filterType === 'matchClasses' ? value : (filterType === 'class' && value !== 'custom' ? '' : matchClasses)
        };
        fetchResults(1, activeTab, newFilters);
      }, 100);
    }
  }, [fetchResults, activeTab, localIsAnalyzing, analysisError, searchTerm, riskFilter, classFilter, referenceClasses, matchClasses]);

  // Handle tab changes properly
  const handleTabChange = useCallback((tab: 'all' | 'word' | 'device') => {
    console.log(`🔄 Tab change: ${activeTab} → ${tab}`);
    setActiveTab(tab);
    setCurrentPage(1);
    
    // Only fetch if analysis is complete and no error
    if (hasLoadedResults.current && !localIsAnalyzing && !analysisError) {
      fetchResults(1, tab);
    }
  }, [activeTab, fetchResults, localIsAnalyzing, analysisError]);

  // Reset all filters
  const handleResetFilters = useCallback(() => {
    console.log('🔄 Resetting all filters');
    setSearchTerm('');
    setRiskFilter('all');
    setClassFilter('all');
    setReferenceClasses('');
    setMatchClasses('');
    setCurrentPage(1);
    
    if (hasLoadedResults.current && !localIsAnalyzing && !analysisError) {
      fetchResults(1, activeTab, {
        searchTerm: '',
        riskFilter: 'all',
        classFilter: 'all',
        referenceClasses: '',
        matchClasses: ''
      });
    }
  }, [fetchResults, activeTab, localIsAnalyzing, analysisError]);

  // Separate effect for updating local analyzing state
  useEffect(() => {
    setLocalIsAnalyzing(isAnalyzing);
  }, [isAnalyzing]);

  // Updated effect for monitoring analysis progress with failure handling
  useEffect(() => {
    if (!currentSessionId || !localIsAnalyzing) {
      return;
    }

    let isMounted = true;
    
    const handleAnalysisCompletion = async () => {
      if (!isMounted) return;
      
      console.log('✅ Analysis completed, loading results...');
      setLocalIsAnalyzing(false);
      hasLoadedResults.current = true;
      
      try {
        await fetchResults(1, activeTab);
        if (onAnalysisComplete) {
          onAnalysisComplete();
        }
      } catch (error) {
        console.error('Failed to load results:', error);
      }
      
      // Clean up intervals and websockets
      if (statusIntervalRef.current) {
        clearInterval(statusIntervalRef.current);
        statusIntervalRef.current = null;
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };

    const handleAnalysisFailure = (errorMessage?: string) => {
      if (!isMounted) return;
      
      console.error('❌ Analysis failed:', errorMessage);
      setLocalIsAnalyzing(false);
      setAnalysisError(errorMessage || 'Analysis failed for unknown reason');
      
      // Clean up intervals and websockets
      if (statusIntervalRef.current) {
        clearInterval(statusIntervalRef.current);
        statusIntervalRef.current = null;
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };

    // Setup WebSocket connection
    try {
      wsRef.current = connectToProgressWebSocket(currentSessionId, (data) => {
        if (!isMounted) return;
        
        if (data.type === 'progress_update') {
          setAnalysisStatus(data);
          setSessionStatus(data.status);
          
          // Handle completion
          if (data.status === 'completed' || 
              (data.processed_comparisons && data.total_comparisons && 
               data.processed_comparisons >= data.total_comparisons)) {
            handleAnalysisCompletion();
          }
          // Handle failure
          else if (data.status === 'failed') {
            handleAnalysisFailure(data.error_message);
          }
        }
      });
    } catch (error) {
      console.error('WebSocket connection failed:', error);
    }

    // Setup polling for status updates with failure handling
    statusIntervalRef.current = setInterval(async () => {
      if (!isMounted) return;
      
      try {
        const status = await getAnalysisStatus(currentSessionId);
        setAnalysisStatus(status);
        setSessionStatus(status.status);
        
        // Handle completion
        if (status.is_complete || status.should_stop_polling || 
            status.status === 'completed' || status.status === 'finished') {
          handleAnalysisCompletion();
        }
        // Handle failure
        else if (status.status === 'failed') {
          handleAnalysisFailure((status as any).error_message);
        }
      } catch (error) {
        console.error('Failed to get analysis status:', error);
        // If status checking fails repeatedly, assume analysis failed
        if (error.message.includes('not found') || error.message.includes('404')) {
          handleAnalysisFailure('Analysis session not found');
        }
      }
    }, 2000);

    return () => {
      isMounted = false;
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      if (statusIntervalRef.current) {
        clearInterval(statusIntervalRef.current);
        statusIntervalRef.current = null;
      }
    };
  }, [currentSessionId, localIsAnalyzing, activeTab, fetchResults, onAnalysisComplete]);

  // Effect to load initial results when component receives analysisResults
  useEffect(() => {
    if (analysisResults && !localIsAnalyzing && !hasLoadedResults.current) {
      console.log('📊 Initial analysis results received (already risk-sorted by backend)');
      setRealTimeResults(analysisResults);
      hasLoadedResults.current = true;
    }
  }, [analysisResults, localIsAnalyzing]);

  // Handle page changes
  const handlePageChange = useCallback((page: number) => {
    if (page !== currentPage && !isLoadingResults && !analysisError) {
      console.log(`📄 Page change: ${currentPage} → ${page}`);
      setCurrentPage(page);
      if (hasLoadedResults.current && !localIsAnalyzing) {
        fetchResults(page, activeTab);
      }
    }
  }, [currentPage, isLoadingResults, fetchResults, activeTab, localIsAnalyzing, analysisError]);

  // Error state rendering
  if (analysisError) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950 p-4">
        <div className="w-full max-w-full mx-auto">
          <div className="bg-white dark:bg-black rounded-xl border border-red-200 dark:border-red-800 p-12">
            <div className="text-center">
              <div className="w-16 h-16 bg-red-100 dark:bg-red-900 rounded-full flex items-center justify-center mx-auto mb-6">
                <svg className="w-8 h-8 text-red-600 dark:text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
              </div>
              
              <h3 className="text-xl font-medium text-red-600 dark:text-red-400 mb-4 font-poppins">
                Analysis Failed
              </h3>
              
              <p className="text-gray-600 dark:text-gray-400 font-poppins text-base mb-6">
                {analysisError}
              </p>
              
              <div className="space-y-4">
                <div className="text-sm text-gray-500 dark:text-gray-400 font-poppins">
                  <p className="mb-2">Possible reasons:</p>
                  <ul className="list-disc list-inside space-y-1 text-left max-w-md mx-auto">
                    <li>Server response format issue</li>
                    <li>Network connectivity problems</li>
                    <li>Database connection issues</li>
                    <li>Server resource limitations</li>
                  </ul>
                </div>
                
                <div className="flex gap-3 justify-center">
                  <button
                    onClick={() => {
                      setAnalysisError(null);
                      setSessionStatus('pending');
                      hasLoadedResults.current = false;
                      // Refresh the page to reload everything
                      window.location.reload();
                    }}
                    className="bg-black dark:bg-white text-white dark:text-black px-6 py-3 rounded-lg font-poppins hover:bg-gray-800 dark:hover:bg-gray-200 transition-colors"
                  >
                    Refresh Page
                  </button>
                  
                  <button
                    onClick={() => {
                      setAnalysisError(null);
                      if (currentSessionId) {
                        // Retry current session
                        fetchResults(1, activeTab);
                      }
                    }}
                    className="bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200 px-6 py-3 rounded-lg font-poppins hover:bg-gray-300 dark:hover:bg-gray-600 transition-colors"
                  >
                    Retry
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Loading states
  if (localIsAnalyzing) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950 p-4">
        <div className="w-full max-w-full mx-auto">
          <div className="bg-white dark:bg-black rounded-xl border border-gray-200 dark:border-gray-800 p-12">
            <div className="text-center">
              <div className="inline-flex items-center px-8 py-4 font-semibold leading-6 text-base shadow rounded-md text-white bg-black dark:bg-white dark:text-black transition ease-in-out duration-150">
                <svg className="animate-spin -ml-1 mr-4 h-6 w-6 text-white dark:text-black" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                <span className="font-poppins text-base">
                  {analysisStatus?.current_step || 'Analyzing logos...'}
                </span>
              </div>
              
              {analysisStatus && (
                <div className="mt-10 space-y-6 max-w-2xl mx-auto">
                  <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-6">
                    <div 
                      className="bg-black dark:bg-white h-6 rounded-full transition-all duration-300"
                      style={{ width: `${analysisStatus.progress_percent || 0}%` }}
                    ></div>
                  </div>
                  
                  <div className="text-center space-y-3">
                    <p className="text-black dark:text-white font-poppins font-medium text-lg">
                      Processed {analysisStatus.processed_comparisons || 0} of {analysisStatus.total_comparisons || 0} comparisons
                    </p>
                    
                    {((analysisStatus.high_risk_found || 0) + (analysisStatus.medium_risk_found || 0)) > 0 && (
                      <p className="text-red-600 dark:text-red-400 font-medium font-poppins text-lg">
                        {(analysisStatus.high_risk_found || 0)} potential infringement{(analysisStatus.high_risk_found || 0) !== 1 ? 's' : ''} found

                      </p>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (isLoadingResults) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950 p-4">
        <div className="w-full max-w-full mx-auto">
          <div className="bg-white dark:bg-black rounded-xl border border-gray-200 dark:border-gray-800 p-12">
            <div className="text-center py-20">
              <div className="inline-flex items-center px-6 py-3 font-semibold leading-6 text-base shadow rounded-md text-white bg-black dark:bg-white dark:text-black transition ease-in-out duration-150">
                <svg className="animate-spin -ml-1 mr-4 h-6 w-6 text-white dark:text-black" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                <span className="font-poppins text-base">Loading Filtered Results...</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Determine which results to display with validation
  const displayResults = realTimeResults || analysisResults;

  // Transform analysis results if they exist but don't have legacy properties
  const processedDisplayResults = displayResults ? {
    ...displayResults,
    batch_results: Array.isArray(displayResults.batch_results) 
      ? displayResults.batch_results.map(transformBatchResult)
      : []
  } : null;

  if (!processedDisplayResults) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950 p-4">
        <div className="w-full max-w-full mx-auto">
          <div className="bg-white dark:bg-black rounded-xl border border-gray-200 dark:border-gray-800 p-12">
            <div className="text-center py-20">
              <h3 className="text-xl font-medium text-black dark:text-white mb-6 font-poppins">
                No Analysis Results
              </h3>
              <p className="text-gray-500 dark:text-gray-400 font-poppins text-base">
                Start an analysis to see results here.
              </p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const pagination = processedDisplayResults?.pagination;
  const totalPages = pagination?.total_pages || 1;

  // Simplified pagination rendering
  const renderPaginationItems = () => {
    const items = [];
    const maxVisiblePages = 5;
    const halfVisible = Math.floor(maxVisiblePages / 2);
    
    let startPage = Math.max(1, currentPage - halfVisible);
    let endPage = Math.min(totalPages, startPage + maxVisiblePages - 1);
    
    if (endPage - startPage < maxVisiblePages - 1) {
      startPage = Math.max(1, endPage - maxVisiblePages + 1);
    }

    if (startPage > 1) {
      items.push(
        <PaginationItem key={1}>
          <PaginationLink onClick={() => handlePageChange(1)} className="cursor-pointer">
            1
          </PaginationLink>
        </PaginationItem>
      );
      
      if (startPage > 2) {
        items.push(
          <PaginationItem key="ellipsis1">
            <PaginationEllipsis />
          </PaginationItem>
        );
      }
    }

    for (let i = startPage; i <= endPage; i++) {
      items.push(
        <PaginationItem key={i}>
          <PaginationLink
            onClick={() => handlePageChange(i)}
            isActive={currentPage === i}
            className="cursor-pointer"
          >
            {i}
          </PaginationLink>
        </PaginationItem>
      );
    }

    if (endPage < totalPages) {
      if (endPage < totalPages - 1) {
        items.push(
          <PaginationItem key="ellipsis2">
            <PaginationEllipsis />
          </PaginationItem>
        );
      }
      
      items.push(
        <PaginationItem key={totalPages}>
          <PaginationLink onClick={() => handlePageChange(totalPages)} className="cursor-pointer">
            {totalPages}
          </PaginationLink>
        </PaginationItem>
      );
    }

    return items;
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <div className="bg-white dark:bg-black border-b border-gray-200 dark:border-gray-800 px-4 py-3">
        <div className="w-full max-w-full mx-auto">
          <AnalysisSummary 
            summary={processedDisplayResults.summary} 
            processingTime={processedDisplayResults.total_processing_time || 0}
          />
        </div>
      </div>
      
      {/* Tab Navigation with Risk-based sorting indication */}
      <div className="bg-white dark:bg-black border-b border-gray-200 dark:border-gray-800 px-4">
        <div className="w-full max-w-full mx-auto">
          <div className="flex items-center justify-between">
            <nav className="-mb-px flex space-x-8">
              {(['all', 'device', 'word'] as const).map((tab) => (
                <button
                  key={tab}
                  onClick={() => handleTabChange(tab)}
                  className={`py-4 px-1 border-b-2 font-medium text-sm font-poppins ${
                    activeTab === tab
                      ? 'border-black dark:border-white text-black dark:text-white'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  {tab === 'all' ? 'All Results' : 
                   tab === 'device' ? 'Device Marks' : 'Word Marks'}
                  {processedDisplayResults.summary && (
                    <span className="ml-2 text-xs bg-gray-100 dark:bg-gray-800 px-2 py-1 rounded">
                      {tab === 'all' ? processedDisplayResults.summary?.filtered_total || processedDisplayResults.summary?.total_comparisons || 0 :
                       tab === 'device' ? processedDisplayResults.summary?.device_mark_count || 0 :
                       processedDisplayResults.summary?.word_mark_count || 0}
                    </span>
                  )}
                </button>
              ))}
            </nav>
            <div className="text-sm text-gray-500 dark:text-gray-400 font-poppins">
              Server-side filtering & sorting active
            </div>
          </div>
        </div>
      </div>
      
      {/* Filters Section */}
      <div className="px-4 py-4">
        <div className="w-full max-w-full mx-auto">
          <ResultsFilters
            searchTerm={searchTerm}
            onSearchChange={(term) => handleFilterChange('search', term)}
            riskFilter={riskFilter}
            onRiskFilterChange={(filter) => handleFilterChange('risk', filter)}
            sortBy=""
            onSortChange={() => {}}
            sortOrder="desc"
            onSortOrderChange={() => {}}
            totalResults={processedDisplayResults.summary?.filtered_total || 0}
            classFilter={classFilter}
            onClassFilterChange={(filter) => handleFilterChange('class', filter)}
            appliedFilters={processedDisplayResults.applied_filters}
            onResetFilters={handleResetFilters}
            referenceClasses={referenceClasses}
            onReferenceClassesChange={(classes) => handleFilterChange('referenceClasses', classes)}
            matchClasses={matchClasses}
            onMatchClassesChange={(classes) => handleFilterChange('matchClasses', classes)}
          />
        </div>
      </div>
      
      <div className="px-4 py-4">
        <div className="w-full max-w-full mx-auto">
          <ResultsGrid 
            batchResults={processedDisplayResults.batch_results}
            onExportToReports={onExportToReports}
            activeTab={activeTab}
            onTabChange={handleTabChange}
            isLoading={isLoadingResults}
          />
        </div>
      </div>
      
      {totalPages > 1 && (
        <div className="bg-white dark:bg-black border-t border-gray-200 dark:border-gray-800 px-4 py-3">
          <div className="w-full max-w-full mx-auto">
            <div className="flex justify-center">
              <Pagination>
                <PaginationContent>
                  <PaginationItem>
                    <PaginationPrevious
                      onClick={() => handlePageChange(Math.max(1, currentPage - 1))}
                      className={currentPage === 1 ? 'pointer-events-none opacity-50' : 'cursor-pointer'}
                    />
                  </PaginationItem>
                  
                  {renderPaginationItems()}
                  
                  <PaginationItem>
                    <PaginationNext
                      onClick={() => handlePageChange(Math.min(totalPages, currentPage + 1))}
                      className={currentPage === totalPages ? 'pointer-events-none opacity-50' : 'cursor-pointer'}
                    />
                  </PaginationItem>
                </PaginationContent>
              </Pagination>
            </div>
            
            {pagination && (
              <div className="text-center text-sm text-gray-500 dark:text-gray-400 mt-3 font-poppins">
                Showing {(currentPage - 1) * resultsPerPage + 1}-{Math.min(currentPage * resultsPerPage, pagination.total)} of {pagination.total} filtered results (Page {currentPage} of {totalPages}) • Server-side filtering applied
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default AnalysisResultsView;

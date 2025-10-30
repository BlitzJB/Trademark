
import React, { useState, useEffect } from 'react';
import AnalysisDashboard from '../components/AnalysisDashboard';
import { AnalysisResponse, BatchResult } from '../types/api';
import { getAnalysisHistory, getReports, getJournals, getAnalysisResults } from '../services/api';

const DashboardPage = () => {
  const [analysisResults, setAnalysisResults] = useState<AnalysisResponse | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisHistory, setAnalysisHistory] = useState<any[]>([]);
  const [exportedReports, setExportedReports] = useState<any[]>([]);
  const [journalHistory, setJournalHistory] = useState<any[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Load initial data from API
  useEffect(() => {
    const loadData = async () => {
      setLoading(true);
      try {
        console.log('🚀 === LOADING DASHBOARD DATA ===');
        
        // Load analysis history with detailed logging
        console.log('📊 Fetching analysis history...');
        const history = await getAnalysisHistory();
        console.log('📋 Analysis history raw response:', history);
        
        if (Array.isArray(history)) {
          console.log(`✅ Setting ${history.length} analysis records`);
          setAnalysisHistory(history);
        } else {
          console.warn('⚠️ Analysis history is not an array:', typeof history);
          setAnalysisHistory([]);
        }

        // Load reports
        console.log('📄 Fetching reports...');
        const reports = await getReports();
        console.log('📄 Reports received:', reports);
        setExportedReports(reports || []);

        // Load journals
        console.log('📚 Fetching journals...');
        const journals = await getJournals();
        console.log('📚 Journals received:', journals);
        setJournalHistory(journals || []);

        console.log('✅ === DASHBOARD DATA LOADED ===');
      } catch (error) {
        console.error('💥 Failed to load initial data:', error);
        setAnalysisHistory([]);
        setExportedReports([]);
        setJournalHistory([]);
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const handleStartAnalysis = async (sessionId: string) => {
    console.log('🔬 Starting analysis with session ID:', sessionId);
    setIsAnalyzing(true);
    setCurrentSessionId(sessionId);
    setAnalysisResults(null);
  };

  const handleAnalysisComplete = async (sessionId?: string) => {
    console.log('✅ Analysis completed for session:', sessionId || currentSessionId);
    try {
      const sessionIdToUse = sessionId || currentSessionId;
      if (sessionIdToUse) {
        const results = await getAnalysisResults(sessionIdToUse, 1, 50);
        console.log('📊 Loaded completed analysis results:', results);
        
        // Convert AnalysisResults to AnalysisResponse format
        const convertedResults: AnalysisResponse = {
          session_id: results.session_id,
          total_reference_images: results.total_reference_images,
          processed_reference_images: results.processed_reference_images,
          total_processing_time: results.total_processing_time,
          summary: {
            total_comparisons: results.summary.total_comparisons,
            high_risk_found: results.summary.high_risk_found,
            medium_risk_found: results.summary.medium_risk_found,
            low_risk_found: results.summary.low_risk_found,
            no_risk_found: results.summary.no_risk_found,
            device_mark_count: results.summary.device_mark_count,
            word_mark_count: results.summary.word_mark_count,
            filtered_total: results.summary.filtered_total,
            total_infringements: results.summary.total_infringements,
            infringement_rate_percent: results.summary.total_comparisons > 0 
              ? (results.summary.total_infringements / results.summary.total_comparisons) * 100 
              : 0
          },
          batch_results: results.batch_results.map((result): BatchResult => ({
            ...result,
            client_text_display: result.client_text_display || result.text1 || '',
            journal_text_display: result.journal_text_display || result.text2 || ''
          })),
          pagination: results.pagination
        };
        
        setAnalysisResults(convertedResults);
        setIsAnalyzing(false);
        
        // Refresh analysis history
        const history = await getAnalysisHistory();
        setAnalysisHistory(history || []);
      }
    } catch (error) {
      console.error('💥 Failed to load completed analysis results:', error);
      setIsAnalyzing(false);
    }
  };

  const handleSelectAnalysis = async (analysisId: string) => {
    const selectedAnalysis = analysisHistory.find(item => item.id === analysisId);
    if (selectedAnalysis) {
      console.log('👆 Selected analysis:', analysisId);
      try {
        const results = await getAnalysisResults(analysisId, 1, 50);
        console.log('📊 Loaded selected analysis results:', results);
        
        // Convert AnalysisResults to AnalysisResponse format
        const convertedResults: AnalysisResponse = {
          session_id: results.session_id,
          total_reference_images: results.total_reference_images,
          processed_reference_images: results.processed_reference_images,
          total_processing_time: results.total_processing_time,
          summary: {
            total_comparisons: results.summary.total_comparisons,
            high_risk_found: results.summary.high_risk_found,
            medium_risk_found: results.summary.medium_risk_found,
            low_risk_found: results.summary.low_risk_found,
            no_risk_found: results.summary.no_risk_found,
            device_mark_count: results.summary.device_mark_count,
            word_mark_count: results.summary.word_mark_count,
            filtered_total: results.summary.filtered_total,
            total_infringements: results.summary.total_infringements,
            infringement_rate_percent: results.summary.total_comparisons > 0 
              ? (results.summary.total_infringements / results.summary.total_comparisons) * 100 
              : 0
          },
          batch_results: results.batch_results.map((result): BatchResult => ({
            ...result,
            client_text_display: result.client_text_display || result.text1 || '',
            journal_text_display: result.journal_text_display || result.text2 || ''
          })),
          pagination: results.pagination
        };
        
        setAnalysisResults(convertedResults);
        setCurrentSessionId(analysisId);
        setIsAnalyzing(false);
      } catch (error) {
        console.error('💥 Failed to load selected analysis results:', error);
      }
    }
  };

  const handleExportToReports = (exportData: any) => {
    console.log('📤 Export to reports:', exportData);
    
    // Add the export data to the reports list immediately
    setExportedReports(prev => [exportData, ...prev]);
    
    // Show success message
    console.log('✅ Report added to Reports view');
  };

  const handleDeleteReport = async (reportId: string) => {
    try {
      // Remove from local state immediately for better UX
      setExportedReports(prev => prev.filter(report => report.id !== reportId));
      
      // Try to delete from backend
      const { deleteReport } = await import('../services/api');
      await deleteReport(reportId);
      
      // Refresh reports from backend
      const reports = await getReports();
      setExportedReports(reports || []);
    } catch (error) {
      console.error('💥 Failed to delete report:', error);
      // If backend delete fails, reload reports to restore state
      const reports = await getReports();
      setExportedReports(reports || []);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto mb-4"></div>
          <p>Loading dashboard data...</p>
        </div>
      </div>
    );
  }

  return (
    <AnalysisDashboard 
      onStartAnalysis={handleStartAnalysis}
      analysisResults={analysisResults}
      isAnalyzing={isAnalyzing}
      analysisHistory={analysisHistory}
      onSelectAnalysis={handleSelectAnalysis}
      exportedReports={exportedReports}
      onDeleteReport={handleDeleteReport}
      onExportToReports={handleExportToReports}
      currentSessionId={currentSessionId}
      onAnalysisComplete={handleAnalysisComplete}
    />
  );
};

export default DashboardPage;

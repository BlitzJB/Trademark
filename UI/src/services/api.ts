const BASE_URL = 'http://localhost:8000';

export interface AnalysisStartRequest {
  journal_pdf: File;
  analysis_type: string; // "device_marks", "word_marks", or "both"
  client_device_limit: number;
  client_word_limit: number;
  visual_weight: number;
  text_weight: number;
}

export interface AnalysisStartResponse {
  session_id: string;
  status: string;
  analysis_type: string;
  estimated_time: string;
}

export interface AnalysisStatus {
  session_id: string;
  status: string;
  is_complete: boolean;
  should_stop_polling: boolean;
  progress_percent: number;
  current_step: string;
  total_comparisons: number;
  processed_comparisons: number;
  high_risk_found: number;
  medium_risk_found: number;
  no_risk_found: number;
  processing_time: number;
}

// Import BatchResult from types/api.ts instead of defining it here
import type { BatchResult, AnalysisResults as TypesAnalysisResults } from '../types/api';

export interface AnalysisResults {
  session_id: string;
  total_reference_images: number;
  processed_reference_images: number;
  total_processing_time: number;
  summary: {
    total_comparisons: number;
    high_risk_found: number;
    medium_risk_found: number;
    low_risk_found: number;
    no_risk_found: number;
    device_mark_count: number;
    word_mark_count: number;
    filtered_total: number;
    total_infringements: number;
  };
  batch_results: BatchResult[];
  pagination: {
    page: number;
    per_page: number;
    total_pages: number;
    total: number;
  };
}

export interface AnalysisRecord {
  id: string;
  date: string;
  journalName: string;
  totalComparisons: number;
  highRiskFound: number;
  mediumRiskFound: number;
  noRiskFound: number;
  infringements: number;
  infringementRate: number;
  processingTime: number;
  status: 'completed' | 'running' | 'failed';
}

export interface AnalysisHistoryItem {
  id: string;
  date: string;
  journalName: string;
  totalComparisons: number;
  highRiskFound: number;
  mediumRiskFound: number;
  noRiskFound: number;
  infringements: number;
  infringementRate: number;
  processingTime: number;
  status: 'completed' | 'running' | 'failed';
}

export interface JournalUploadResponse {
  journal_id: string;
  filename: string;
  device_entries: number;
  word_entries: number;
  status: string;
}

export interface Journal {
  id: string;
  journal_no: string;
  journal_date: string;
  upload_date: string;
  total_device_entries: number;
  total_word_entries: number;
  status: string;
  pdf_filename: string;
}

export interface JournalRecord {
  id: string;
  journal_no: string;
  journal_date: string;
  total_device_entries: number;
  total_word_entries: number;
  status: string;
  upload_date: string;
  pdf_filename: string;
  pdf_path?: string;
}

export interface JournalData {
  journal_info: Journal;
  entries: any[];
  pagination: {
    page: number;
    per_page: number;
    total: number;
    pages: number;
  };
}

export interface Report {
  id: string;
  session_id: string;
  title: string;
  type: string;
  format: string;
  created_at: string;
  total_results: number;
}

export interface ClientData {
  device_marks: number;
  word_marks: number;
  total: number;
}

// Enhanced error handling
const handleApiError = async (response: Response, endpoint: string) => {
  let errorMessage = `API Error at ${endpoint}: ${response.status}`;
  
  try {
    const errorText = await response.text();
    if (errorText) {
      errorMessage += ` - ${errorText}`;
    }
  } catch (e) {
    console.warn('Could not parse error response');
  }
  
  console.error(errorMessage);
  throw new Error(errorMessage);
};

const makeApiCall = async (url: string, options?: RequestInit) => {
  try {
    console.log(`Making API call to: ${url}`);
    const response = await fetch(url, {
      ...options,
      headers: {
        'Accept': 'application/json',
        ...options?.headers,
      },
    });

    if (!response.ok) {
      await handleApiError(response, url);
    }

    return response;
  } catch (error) {
    if (error instanceof TypeError && error.message === 'Load failed') {
      console.error(`Network error - Backend not available at ${url}`);
      throw new Error(`Backend server is not running or not accessible at ${BASE_URL}. Please start your backend server.`);
    }
    throw error;
  }
};

// Updated Analysis API to match backend exactly
export const startAnalysis = async (data: AnalysisStartRequest): Promise<AnalysisStartResponse> => {
  console.log('🔍 Starting analysis with backend API...');
  console.log('📊 Analysis request data:', {
    filename: data.journal_pdf.name,
    analysis_type: data.analysis_type,
    client_device_limit: data.client_device_limit,
    client_word_limit: data.client_word_limit,
    visual_weight: data.visual_weight,
    text_weight: data.text_weight
  });

  const formData = new FormData();
  formData.append('journal_pdf', data.journal_pdf);
  formData.append('analysis_type', data.analysis_type);
  formData.append('client_device_limit', data.client_device_limit.toString());
  formData.append('client_word_limit', data.client_word_limit.toString());
  formData.append('visual_weight', data.visual_weight.toString());
  formData.append('text_weight', data.text_weight.toString());

  try {
    const response = await makeApiCall(`${BASE_URL}/api/analysis/start`, {
      method: 'POST',
      body: formData,
    });

    const result = await response.json();
    console.log('✅ Analysis started successfully:', result);
    return result;
  } catch (error) {
    console.error('❌ Failed to start analysis:', error);
    throw error;
  }
};

export const getAnalysisStatus = async (sessionId: string): Promise<AnalysisStatus> => {
  try {
    console.log('🔍 Fetching analysis status for session:', sessionId);
    const response = await makeApiCall(`${BASE_URL}/api/analysis/${sessionId}/status`);
    
    const result = await response.json();
    console.log('📊 Analysis status received:', result);
    return result;
  } catch (error) {
    console.error('❌ Failed to get analysis status:', error);
    throw error;
  }
};

export const getAnalysisResults = async (
  sessionId: string,
  page: number = 1,
  perPage: number = 50,
  comparisonType?: 'word' | 'device',
  excludeNoRisk: boolean = true
): Promise<AnalysisResults> => {
  try {
    const excludeNoRiskStr = excludeNoRisk ? 'true' : 'false';
    let url = `${BASE_URL}/api/analysis/${sessionId}/results?page=${page}&per_page=${perPage}&exclude_no_risk=${excludeNoRiskStr}`;
    if (comparisonType) {
      url += `&comparison_type=${comparisonType}`;
    }
    
    console.log(`🔍 API Call: ${url}`);
    
    // Use fetch directly instead of makeApiCall to avoid potential issues
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
    });
    
    console.log(`📡 Response status: ${response.status}`);
    console.log(`📡 Response headers:`, Object.fromEntries(response.headers.entries()));
    
    if (!response.ok) {
      const errorText = await response.text();
      console.error(`❌ API Error ${response.status}:`, errorText);
      throw new Error(`API Error ${response.status}: ${errorText}`);
    }
    
    // Get the raw response text first
    const responseText = await response.text();
    console.log(`📄 Raw response length: ${responseText.length}`);
    console.log(`📄 Response preview: ${responseText.substring(0, 200)}...`);
    
    // Parse JSON
    let result;
    try {
      result = JSON.parse(responseText);
    } catch (parseError) {
      console.error('❌ JSON Parse Error:', parseError);
      console.error('❌ Raw response:', responseText.substring(0, 1000));
      throw new Error('Invalid JSON response from server');
    }
    
    console.log(`📊 Parsed result keys:`, Object.keys(result));
    console.log(`📊 Batch results length:`, result.batch_results?.length);
    
    // Validate the response structure
    if (!result || typeof result !== 'object') {
      throw new Error('Invalid response format - not an object');
    }
    
    if (!Array.isArray(result.batch_results)) {
      console.error('❌ batch_results is not an array:', result.batch_results);
      throw new Error('Invalid response format - batch_results is not an array');
    }
    
    // Transform and return
    const transformedResults: AnalysisResults = {
      session_id: result.session_id,
      total_reference_images: result.total_reference_images || 0,
      processed_reference_images: result.processed_reference_images || 0,
      total_processing_time: result.total_processing_time || 0,
      summary: {
        total_comparisons: result.summary?.total_comparisons || 0,
        high_risk_found: result.summary?.high_risk_found || 0,
        medium_risk_found: result.summary?.medium_risk_found || 0,
        low_risk_found: result.summary?.low_risk_found || 0,
        no_risk_found: result.summary?.no_risk_found || 0,
        device_mark_count: result.summary?.device_mark_count || 0,
        word_mark_count: result.summary?.word_mark_count || 0,
        filtered_total: result.summary?.filtered_total || 0,
        total_infringements: result.summary?.total_infringements || 0
      },
      batch_results: result.batch_results || [],
      pagination: {
        page: result.pagination?.page || page,
        per_page: result.pagination?.per_page || perPage,
        total_pages: result.pagination?.total_pages || 1,
        total: result.pagination?.total || 0
      }
    };
    
    console.log(`✅ Successfully transformed results:`, transformedResults);
    return transformedResults;
    
  } catch (error) {
    console.error('❌ getAnalysisResults error:', error);
    console.error('❌ Error stack:', error.stack);
    throw error;
  }
};


// New function to get risk breakdown
export const getRiskBreakdown = async (sessionId: string) => {
  try {
    console.log(`🔍 Fetching risk breakdown for session: ${sessionId}`);
    const response = await makeApiCall(`${BASE_URL}/api/analysis/${sessionId}/risk-breakdown`);
    
    const result = await response.json();
    console.log('📊 Risk breakdown received:', result);
    return result;
  } catch (error) {
    console.error('❌ Failed to get risk breakdown:', error);
    throw error;
  }
};

// New function to get analysis summary
export const getAnalysisSummary = async (sessionId: string) => {
  try {
    console.log(`🔍 Fetching analysis summary for session: ${sessionId}`);
    const response = await makeApiCall(`${BASE_URL}/api/analysis/${sessionId}/summary`);
    
    const result = await response.json();
    console.log('📊 Analysis summary received:', result);
    return result;
  } catch (error) {
    console.error('❌ Failed to get analysis summary:', error);
    throw error;
  }
};

export const getAnalysisHistory = async (): Promise<AnalysisRecord[]> => {
  try {
    console.log('🔍 Fetching analysis history from backend...');
    const response = await makeApiCall(`${BASE_URL}/api/analysis/history`);
    
    const data = await response.json();
    console.log('📊 Analysis history fetched:', data);
    
    // Transform backend data to match AnalysisRecord interface if needed
    if (Array.isArray(data)) {
      return data.map(item => ({
        id: item.id || item.session_id,
        date: item.date || item.created_at,
        journalName: item.journalName || item.journal_name || 'Unknown Journal',
        totalComparisons: item.totalComparisons || item.total_comparisons || 0,
        highRiskFound: item.highRiskFound || item.high_risk_found || 0,
        mediumRiskFound: item.mediumRiskFound || item.medium_risk_found || 0,
        noRiskFound: item.noRiskFound || item.no_risk_found || 0,
        infringements: item.infringements || (item.high_risk_found + item.medium_risk_found) || 0,
        infringementRate: item.infringementRate || item.infringement_rate || 0,
        processingTime: item.processingTime || item.processing_time || 0,
        status: item.status || 'completed'
      }));
    }
    
    return [];
  } catch (error) {
    console.error('❌ Failed to get analysis history:', error);
    return [];
  }
};

// Journal API - not implemented in backend yet
export const uploadJournal = async (journalPdf: File): Promise<JournalUploadResponse> => {
  console.log('📄 Journal upload not yet implemented in backend');
  return {
    journal_id: `journal-${Date.now()}`,
    filename: journalPdf.name,
    device_entries: Math.floor(Math.random() * 100),
    word_entries: Math.floor(Math.random() * 50),
    status: 'uploaded'
  };
};

export const getJournals = async (): Promise<JournalRecord[]> => {
  try {
    console.log('🔍 Fetching journals from API...');
    const response = await makeApiCall(`${BASE_URL}/api/journals`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log('📊 Journal data received:', data);
    
    return Array.isArray(data) ? data : [];
  } catch (error) {
    console.error('❌ Failed to get journals:', error);
    throw error;
  }
};

export const getJournalData = async (
  journalId: string,
  page: number = 1,
  perPage: number = 100,
  entryType: string = 'all'
): Promise<any> => {
  try {
    console.log(`🔍 Fetching journal data: ${journalId}, page: ${page}, perPage: ${perPage}`);
    
    const params = new URLSearchParams({
      page: page.toString(),
      per_page: perPage.toString(),
      entry_type: entryType
    });
    
    // FIXED: Added missing /api prefix
    const response = await fetch(`${BASE_URL}/api/journals/${journalId}/data?${params}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log(`✅ Journal data loaded: ${data.entries?.length || 0} entries of ${data.pagination?.total || 0} total`);
    
    return data;
  } catch (error) {
    console.error('❌ Error fetching journal data:', error);
    throw error;
  }
};

export const getJournalById = async (journalId: string): Promise<JournalRecord | null> => {
  try {
    console.log(`🔍 Fetching journal with ID: ${journalId}`);
    const response = await makeApiCall(`${BASE_URL}/api/journals/${journalId}`);
    
    if (!response.ok) {
      if (response.status === 404) {
        console.error('❌ Journal not found');
        return null;
      }
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log('📊 Journal data received:', data);
    
    return data;
  } catch (error) {
    console.error('❌ Failed to get journal by ID:', error);
    throw error;
  }
};

// Report API - updated to match backend
export const exportReport = async (data: {
  session_id: string;
  format: string;
  title: string;
  selected_results: any[];
}): Promise<{ report_id: string; download_url: string; format: string; total_results: number }> => {
  try {
    console.log('📄 Exporting report...');
    const formData = new FormData();
    formData.append('session_id', data.session_id);
    formData.append('title', data.title);
    formData.append('report_type', 'analysis');
    formData.append('format', data.format);

    const response = await makeApiCall(`${BASE_URL}/api/reports/export`, {
      method: 'POST',
      body: formData,
    });

    const result = await response.json();
    console.log('✅ Report exported:', result);
    
    return {
      report_id: result.report_id,
      download_url: `${BASE_URL}/api/reports/${result.report_id}/download`,
      format: data.format,
      total_results: data.selected_results.length
    };
  } catch (error) {
    console.error('❌ Failed to export report:', error);
    throw error;
  }
};

export const getReports = async (): Promise<Report[]> => {
  try {
    console.log('🔍 Fetching reports from backend...');
    const response = await makeApiCall(`${BASE_URL}/api/reports`);
    
    const data = await response.json();
    console.log('📊 Reports fetched:', data);
    
    if (data.reports && Array.isArray(data.reports)) {
      return data.reports;
    }
    
    return [];
  } catch (error) {
    console.error('❌ Failed to get reports:', error);
    return [];
  }
};

export const downloadReport = async (reportId: string): Promise<Blob> => {
  throw new Error('❌ Download report endpoint not yet implemented');
};

export const deleteReport = async (reportId: string): Promise<{ message: string }> => {
  throw new Error('❌ Delete report endpoint not yet implemented');
};

// Client Data API - updated to match backend structure
export const getClientData = async (): Promise<ClientData> => {
  try {
    console.log('🔍 Fetching client data from backend database...');
    const response = await makeApiCall(`${BASE_URL}/api/clients`);
    
    const data = await response.json();
    console.log('📊 Client data fetched from database:', data);
    
    return {
      device_marks: data.device_marks || 0,
      word_marks: data.word_marks || 0,
      total: data.total || 0
    };
  } catch (error) {
    console.error('❌ Failed to get client data:', error);
    return { device_marks: 0, word_marks: 0, total: 0 };
  }
};

export const getClientDeviceMarks = async (page: number = 1, perPage: number = 200): Promise<any> => {
  try {
    console.log(`🔍 Fetching client device marks: page ${page}, perPage ${perPage}`);
    
    const params = new URLSearchParams({
      page: page.toString(),
      per_page: perPage.toString()
    });
    
    const response = await fetch(`${BASE_URL}/api/clients/device-marks?${params}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log(`✅ Client device marks loaded: ${data.device_marks?.length || 0} of ${data.pagination?.total || 0} total`);
    
    return data;
  } catch (error) {
    console.error('❌ Error fetching client device marks:', error);
    throw error;
  }
};

export const getClientWordMarks = async (page: number = 1, perPage: number = 200): Promise<any> => {
  try {
    console.log(`🔍 Fetching client word marks: page ${page}, perPage ${perPage}`);
    
    const params = new URLSearchParams({
      page: page.toString(),
      per_page: perPage.toString()
    });
    
    const response = await fetch(`${BASE_URL}/api/clients/word-marks?${params}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log(`✅ Client word marks loaded: ${data.word_marks?.length || 0} of ${data.pagination?.total || 0} total`);
    
    return data;
  } catch (error) {
    console.error('❌ Error fetching client word marks:', error);
    throw error;
  }
};

// Health Check
export const healthCheck = async (): Promise<{ status: string; timestamp: string; version: string }> => {
  try {
    const response = await makeApiCall(`${BASE_URL}/api/health`);
    const result = await response.json();
    console.log('✅ Health check successful:', result);
    return result;
  } catch (error) {
    console.error('❌ Failed to check health:', error);
    throw error;
  }
};

// WebSocket connection for real-time progress - updated to match backend
export const connectToProgressWebSocket = (sessionId: string, onMessage: (data: any) => void): WebSocket => {
  try {
    const ws = new WebSocket(`ws://localhost:8000/api/analysis/${sessionId}/progress`);
    
    ws.onopen = () => {
      console.log('🔌 WebSocket connected for session:', sessionId);
    };
    
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log('📨 WebSocket message:', data);
        onMessage(data);
      } catch (error) {
        console.error('❌ Failed to parse WebSocket message:', error);
      }
    };
    
    ws.onerror = (error) => {
      console.error('❌ WebSocket error:', error);
    };
    
    ws.onclose = (event) => {
      console.log('🔌 WebSocket disconnected for session:', sessionId, 'Code:', event.code, 'Reason:', event.reason);
    };
    
    return ws;
  } catch (error) {
    console.error('❌ Failed to create WebSocket connection:', error);
    // Return a mock WebSocket that doesn't do anything
    return {
      close: () => {},
      onopen: null,
      onmessage: null,
      onerror: null,
      onclose: null
    } as any;
  }
};

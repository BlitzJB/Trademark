
import React, { useState } from 'react';
import { AnalysisResponse, BatchResult } from '../types/api';
import DashboardSidebar from './DashboardSidebar';
import ResultsGrid from './ResultsGrid';
import AnalysisSummary from './AnalysisSummary';

interface DashboardProps {
  analysisResults: AnalysisResponse;
}

const Dashboard: React.FC<DashboardProps> = ({ analysisResults }) => {
  const [activeTab, setActiveTab] = useState<'all' | 'word' | 'device'>('all');

  return (
    <div className="min-h-screen bg-background text-foreground">
      <div className="flex">
        <DashboardSidebar 
          analysisResults={analysisResults}
          activeView="results"
          onViewChange={() => {}}
        />
        
        <main className="flex-1 ml-80 p-8">
          <div className="max-w-7xl mx-auto">
            <div className="mb-8">
              <h1 className="text-4xl font-bold text-foreground mb-4">Analysis Dashboard</h1>
              <div className="w-24 h-1 bg-primary rounded-full"></div>
            </div>
            
            <AnalysisSummary 
              summary={analysisResults.summary} 
              processingTime={analysisResults.total_processing_time} 
            />
            
            <ResultsGrid 
              batchResults={analysisResults.batch_results || []} 
              activeTab={activeTab}
              onTabChange={setActiveTab}
            />
          </div>
        </main>
      </div>
    </div>
  );
};

export default Dashboard;

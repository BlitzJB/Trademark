
import React, { useEffect, useState } from 'react';
import { AnalysisResponse } from '../types/api';
import { Home, Layout, FileText, TrendingUp, Clock, Database, BookOpen } from 'lucide-react';
import { getAnalysisHistory } from '../services/api';


interface DashboardSidebarProps {
  analysisResults: AnalysisResponse | null;
  activeView: 'home' | 'results' | 'reports' | 'timeline' | 'client-database' | 'journal-data';
  onViewChange: (view: 'home' | 'results' | 'reports' | 'timeline' | 'client-database' | 'journal-data') => void;
}

const DashboardSidebar: React.FC<DashboardSidebarProps> = ({ 
  analysisResults, 
  activeView, 
  onViewChange 
}) => {
  const [quickStats, setQuickStats] = useState({
    thisWeek: 0,
    infringements: 0,
    accuracy: 0
  });
  const [loading, setLoading] = useState(true);
  const [analysisHistory, setAnalysisHistory] = useState<any[]>([]);

  // Load real stats from API
  useEffect(() => {
    const loadQuickStats = async () => {
      try {
        setLoading(true);
        console.log('Loading quick stats from backend...');
        const history = await getAnalysisHistory();
        setAnalysisHistory(history);
        
        // Calculate real stats from API data - HIGH RISK ONLY
        const thisWeekAnalyses = history.length;
        // FIXED: Use correct property names from AnalysisRecord interface
        const highRiskInfringements = history.reduce((sum, analysis) => {
          return sum + (analysis.highRiskFound || 0);
        }, 0);
        const totalComparisons = history.reduce((sum, analysis) => sum + (analysis.totalComparisons || 0), 0);
        const accuracy = totalComparisons > 0 ? ((totalComparisons - highRiskInfringements) / totalComparisons * 100) : 0;

        setQuickStats({
          thisWeek: thisWeekAnalyses,
          infringements: highRiskInfringements, // Only high risk
          accuracy: Math.round(accuracy * 10) / 10
        });

        console.log('Quick stats loaded (HIGH RISK ONLY):', { thisWeekAnalyses, highRiskInfringements, accuracy });
      } catch (error) {
        console.error('Failed to load quick stats:', error);
        setQuickStats({ thisWeek: 0, infringements: 0, accuracy: 0 });
        setAnalysisHistory([]);
      } finally {
        setLoading(false);
      }
    };

    loadQuickStats();
  }, []);

  const menuItems = [
    { id: 'home', label: 'Home Page', icon: Home },
    { id: 'results', label: 'Analysis Results', icon: Layout },
    { id: 'reports', label: 'Reports', icon: FileText },
    { id: 'timeline', label: 'Timeline', icon: Clock },
    { id: 'client-database', label: 'Client Database', icon: Database },
    { id: 'journal-data', label: 'Journal Data', icon: BookOpen },
  ];

  return (
    <aside className="fixed left-0 top-16 h-[calc(100vh-4rem)] w-64 bg-white dark:bg-black border-r border-gray-200 dark:border-gray-800 overflow-y-auto">
      <div className="p-6">
        <nav className="space-y-2 mb-8">
          {menuItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeView === item.id;
            
            return (
              <button
                key={item.id}
                onClick={() => onViewChange(item.id as any)}
                className={`w-full flex items-center space-x-3 px-4 py-3 text-left transition-colors rounded-xl font-poppins ${
                  isActive
                    ? 'bg-black dark:bg-white text-white dark:text-black'
                    : 'text-black dark:text-white hover:bg-gray-50 dark:hover:bg-gray-900'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span className="text-sm font-medium">{item.label}</span>
              </button>
            );
          })}
        </nav>

        
      </div>
    </aside>
  );
};

export default DashboardSidebar;

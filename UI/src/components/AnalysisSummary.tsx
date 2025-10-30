
import React from 'react';
import { AnalysisSummary as SummaryType } from '../types/api';

interface AnalysisSummaryProps {
  summary: SummaryType;
  processingTime: number;
}

const AnalysisSummary: React.FC<AnalysisSummaryProps> = ({ summary, processingTime }) => {
  return (
    <div className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-xl p-8 mb-8">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
        <div className="text-center">
          <div className="text-4xl font-poppins font-bold text-black dark:text-white mb-2">
            {summary.total_infringements}
          </div>
          <div className="text-black dark:text-white text-lg font-poppins font-semibold mb-2">
            Potential Infringements
          </div>
          <div className="text-gray-500 dark:text-gray-400 text-sm font-poppins">
            High-risk matches
          </div>
        </div>

        <div className="text-center">
          <div className="text-4xl font-poppins font-bold text-black dark:text-white mb-2">
            {summary.total_comparisons.toLocaleString()}
          </div>
          <div className="text-black dark:text-white text-lg font-poppins font-semibold mb-2">
            Total Comparisons
          </div>
          <div className="text-gray-500 dark:text-gray-400 text-sm font-poppins">
            Logos analyzed
          </div>
        </div>

        <div className="text-center">
          <div className="text-4xl font-poppins font-bold text-black dark:text-white mb-2">
            {processingTime.toFixed(2)}s
          </div>
          <div className="text-black dark:text-white text-lg font-poppins font-semibold mb-2">
            Processing Time
          </div>
          <div className="text-gray-500 dark:text-gray-400 text-sm font-poppins">
            Analysis completed
          </div>
        </div>
      </div>
    </div>
  );
};

export default AnalysisSummary;

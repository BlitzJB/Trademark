import React, { useMemo } from 'react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, BarChart, Bar } from 'recharts';
import { TrendingDown, Calendar, BarChart3 } from 'lucide-react';

interface InfringementTrendsChartProps {
  className?: string;
  analysisHistory?: any[];
}

const InfringementTrendsChart: React.FC<InfringementTrendsChartProps> = ({ 
  className = '',
  analysisHistory = []
}) => {
  // Process dynamic analysis history data
  const trendData = React.useMemo(() => {
    console.log('🔍 InfringementTrendsChart Debug:', {
      analysisHistoryLength: analysisHistory?.length || 0,
      sampleAnalysis: analysisHistory?.[0] || 'none',
      analysisKeys: analysisHistory?.[0] ? Object.keys(analysisHistory[0]) : 'none'
    });

    if (!analysisHistory || analysisHistory.length === 0) {
      console.log('❌ No analysis history provided');
      return [];
    }

    // FIXED: More flexible filtering - don't require high_risk_found to be defined
    const sortedHistory = analysisHistory
      .filter(analysis => {
        // Accept analysis if it has any of these properties
        const hasRiskData = analysis.high_risk_found !== undefined || 
                           analysis.highRiskFound !== undefined ||
                           analysis.total_comparisons !== undefined ||
                           analysis.totalComparisons !== undefined;
        
        console.log('🔍 Analysis filter check:', {
          id: analysis.id?.substring(0, 8) || 'unknown',
          high_risk_found: analysis.high_risk_found,
          highRiskFound: analysis.highRiskFound,
          hasRiskData
        });
        
        return hasRiskData;
      })
      .sort((a, b) => {
        const dateA = new Date(a.completed_at || a.created_at || a.date || Date.now()).getTime();
        const dateB = new Date(b.completed_at || b.created_at || b.date || Date.now()).getTime();
        return dateA - dateB;
      })
      .slice(-10);

    console.log('✅ Filtered and sorted history:', {
      originalLength: analysisHistory.length,
      filteredLength: sortedHistory.length
    });

    const processedData = sortedHistory.map((analysis, index) => {
      const highRisk = analysis.high_risk_found || analysis.highRiskFound || 0;
      const result = {
        journal: `Analysis ${index + 1}`,
        infringements: highRisk,
        date: analysis.completed_at || analysis.created_at || analysis.date || new Date().toISOString(),
        sessionId: analysis.session_id || analysis.id
      };
      
      console.log('📊 Processed data point:', result);
      return result;
    });

    console.log('🎯 Final trend data:', processedData);
    return processedData;
  }, [analysisHistory]);

  // Calculate trend metrics from real data
  const totalInfringements = trendData.reduce((sum, item) => sum + item.infringements, 0);
  const avgInfringements = trendData.length > 0 ? Math.round(totalInfringements / trendData.length) : 0;
  const peakInfringements = trendData.length > 0 ? Math.max(...trendData.map(d => d.infringements)) : 0;
  
  // Calculate trend direction
  let trendDirection = 'neutral';
  let trendPercentage = 0;
  
  if (trendData.length >= 2) {
    const lastTwo = trendData.slice(-2);
    if (lastTwo[1].infringements !== lastTwo[0].infringements) {
      trendDirection = lastTwo[1].infringements > lastTwo[0].infringements ? 'up' : 'down';
      trendPercentage = lastTwo[0].infringements > 0 
        ? Math.abs(((lastTwo[1].infringements - lastTwo[0].infringements) / lastTwo[0].infringements) * 100)
        : 100;
    }
  }

  // Custom tooltip component
  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload;
      return (
        <div className="bg-white dark:bg-gray-900 border border-gray-300 dark:border-gray-600 rounded-lg p-3 shadow-lg">
          <div className="flex items-center space-x-2 mb-2">
            <Calendar className="w-4 h-4 text-gray-500" />
            <span className="text-sm font-poppins font-medium text-black dark:text-white">
              {label}
            </span>
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400 mb-2">
            {new Date(data.date).toLocaleDateString('en-US', { 
              weekday: 'short', 
              year: 'numeric', 
              month: 'short', 
              day: 'numeric' 
            })}
          </div>
          <div className="flex items-center space-x-2">
            <div className="w-3 h-3 bg-red-500 rounded-full"></div>
            <span className="text-sm font-poppins font-bold text-black dark:text-white">
              {payload[0].value} infringements
            </span>
          </div>
        </div>
      );
    }
    return null;
  };

  // Show empty state if no data
  if (trendData.length === 0) {
    return (
      <div className={className}>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 bg-red-50 dark:bg-red-900/20 rounded-lg flex items-center justify-center">
              <BarChart3 className="w-4 h-4 text-red-500" />
            </div>
            <div>
              <h3 className="text-base font-poppins font-semibold text-black dark:text-white">Infringement Trends</h3>
              <p className="text-xs font-poppins text-gray-500 dark:text-gray-400">Analysis history trends</p>
            </div>
          </div>
        </div>
        
        <div className="text-center py-12">
          <p className="text-sm text-gray-500 dark:text-gray-400 font-poppins">
            No analysis history available yet. Run some analyses to see trends here.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className={className}>
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center space-x-3">
          <div className="w-8 h-8 bg-red-50 dark:bg-red-900/20 rounded-lg flex items-center justify-center">
            <BarChart3 className="w-4 h-4 text-red-500" />
          </div>
          <div>
            <h3 className="text-base font-poppins font-semibold text-black dark:text-white">Infringement Trends</h3>
            <p className="text-xs font-poppins text-gray-500 dark:text-gray-400">Last {trendData.length} analyses</p>
          </div>
        </div>
        {trendDirection !== 'neutral' && (
          <div className="flex items-center space-x-2">
            <TrendingDown className={`w-4 h-4 ${trendDirection === 'down' ? 'text-green-500' : 'text-red-500'}`} />
            <span className={`text-xs font-poppins font-medium ${trendDirection === 'down' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
              {trendDirection === 'down' ? '↓' : '↑'} {trendPercentage.toFixed(1)}%
            </span>
          </div>
        )}
      </div>

     
      {/* Chart */}
      <div className="h-48 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={trendData} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
            <CartesianGrid 
              strokeDasharray="3 3" 
              stroke="#e5e7eb" 
              className="dark:stroke-gray-700" 
            />
            <XAxis 
              dataKey="journal" 
              axisLine={true}
              tickLine={true}
              tick={{ 
                fontSize: 10, 
                fill: '#374151',
                fontFamily: 'Poppins'
              }}
              stroke="#6b7280"
              className="dark:stroke-gray-400"
            />
            <YAxis 
              axisLine={true}
              tickLine={true}
              tick={{ 
                fontSize: 10, 
                fill: '#374151',
                fontFamily: 'Poppins'
              }}
              stroke="#6b7280"
              className="dark:stroke-gray-400"
              domain={[0, 'dataMax + 5']}
            />
            <Tooltip content={<CustomTooltip />} />
            <Line 
              type="monotone" 
              dataKey="infringements" 
              stroke="#ef4444" 
              strokeWidth={2}
              dot={{ 
                fill: '#ef4444', 
                strokeWidth: 2, 
                r: 4,
                stroke: '#ffffff'
              }}
              activeDot={{ 
                r: 6, 
                fill: '#ef4444', 
                stroke: '#ffffff', 
                strokeWidth: 2
              }}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      
     
    </div>
  );
};

export default InfringementTrendsChart;

import React from 'react';
import { Filter, Search, X } from 'lucide-react';

interface ResultsFiltersProps {
  searchTerm: string;
  onSearchChange: (term: string) => void;
  riskFilter: string;
  onRiskFilterChange: (filter: string) => void;
  sortBy: string;
  onSortChange: (sort: string) => void;
  sortOrder: 'asc' | 'desc';
  onSortOrderChange: (order: 'asc' | 'desc') => void;
  totalResults: number;
  classFilter?: string;
  onClassFilterChange?: (filter: string) => void;
  referenceClasses?: string;
  onReferenceClassesChange?: (classes: string) => void;
  matchClasses?: string;
  onMatchClassesChange?: (classes: string) => void;
  // Combined callback that guarantees atomic updates
  onApplyClassFilters?: (referenceClasses: string, matchClasses: string) => void;
  appliedFilters?: any;
  onResetFilters?: () => void;
}

const ResultsFilters: React.FC<ResultsFiltersProps> = ({
  searchTerm,
  onSearchChange,
  riskFilter,
  onRiskFilterChange,
  sortBy,
  onSortChange,
  sortOrder,
  onSortOrderChange,
  totalResults,
  classFilter = 'all',
  onClassFilterChange = () => {},
  referenceClasses = '',
  onReferenceClassesChange = () => {},
  matchClasses = '',
  onMatchClassesChange = () => {},
  onApplyClassFilters = null, // NEW: Direct apply callback
  appliedFilters,
  onResetFilters = () => {},
}) => {
  const [localSearchTerm, setLocalSearchTerm] = React.useState(searchTerm);
  const [localReferenceClasses, setLocalReferenceClasses] = React.useState(referenceClasses || '');
  const [localMatchClasses, setLocalMatchClasses] = React.useState(matchClasses || '');
  
  const hasActiveFilters = searchTerm || riskFilter !== 'all' || classFilter !== 'all' || 
    (referenceClasses || matchClasses);

  const handleSearchKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      onSearchChange(localSearchTerm);
    }
  };

  const handleSearchInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setLocalSearchTerm(e.target.value);
  };

  // FIXED: Ensure atomic application of both filters
  const applyClassFilters = () => {
    console.log('🔄 Applying class filters:', {
      localReferenceClasses,
      localMatchClasses,
      hasDirectCallback: !!onApplyClassFilters
    });
    
    if (onApplyClassFilters) {
      // Use direct callback that handles both values atomically
      onApplyClassFilters(localReferenceClasses, localMatchClasses);
    } else {
      // Fallback: Update individual values but trigger search after both
      console.warn('Using fallback method - may cause timing issues');
      onReferenceClassesChange(localReferenceClasses);
      onMatchClassesChange(localMatchClasses);
    }
  };

  const handleReferenceClassesInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newValue = e.target.value;
    setLocalReferenceClasses(newValue);
  };

  const handleMatchClassesInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newValue = e.target.value;
    setLocalMatchClasses(newValue);
  };

  // Sync with props
  React.useEffect(() => {
    setLocalSearchTerm(searchTerm);
  }, [searchTerm]);

  React.useEffect(() => {
    setLocalReferenceClasses(referenceClasses || '');
  }, [referenceClasses]);

  React.useEffect(() => {
    setLocalMatchClasses(matchClasses || '');
  }, [matchClasses]);

  return (
    <div className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-xl p-6 mb-6">
      <div className="space-y-4">
        {/* Search Bar */}
        <div className="flex-1 max-w-md">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              placeholder="Search across all results... (Press Enter to search)"
              value={localSearchTerm}
              onChange={handleSearchInputChange}
              onKeyPress={handleSearchKeyPress}
              className="w-full pl-10 pr-4 py-2 border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-lg focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black font-poppins text-sm placeholder:text-gray-500 dark:placeholder:text-gray-400"
            />
          </div>
        </div>

        {/* Filter Row */}
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between space-y-4 lg:space-y-0 lg:space-x-4">
          <div className="flex flex-col sm:flex-row sm:items-center space-y-3 sm:space-y-0 sm:space-x-4">
            {/* Risk Level Filter */}
            <div className="flex items-center space-x-2">
              <Filter className="w-4 h-4 text-gray-500" />
              <select
                value={riskFilter}
                onChange={(e) => onRiskFilterChange(e.target.value)}
                className="border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-lg px-3 py-2 text-sm font-poppins focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black"
              >
                <option value="all">All Risk Levels</option>
                <option value="high">High Risk (≥90%)</option>
                <option value="medium">Medium Risk (75-89%)</option>
                <option value="low">Low Risk (&lt;75%)</option>
              </select>
            </div>

            {/* Class Filter */}
            <div className="flex items-center space-x-2">
              <span className="text-sm font-poppins text-gray-500">Classes:</span>
              <select
                value={classFilter}
                onChange={(e) => onClassFilterChange(e.target.value)}
                className="border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-lg px-3 py-2 text-sm font-poppins focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black"
              >
                <option value="all">All Classes</option>
                <option value="same">Same Class Only</option>
                <option value="custom">Custom Selection</option>
              </select>
            </div>
          </div>

          {/* Reset Filters Button */}
          {hasActiveFilters && (
            <button
              onClick={() => {
                onResetFilters();
                setLocalReferenceClasses('');
                setLocalMatchClasses('');
                setLocalSearchTerm('');
              }}
              className="flex items-center space-x-2 px-3 py-2 text-sm font-poppins text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 transition-colors"
            >
              <X className="w-4 h-4" />
              <span>Reset Filters</span>
            </button>
          )}
        </div>

        {/* Custom Class Selection Inputs */}
        {classFilter === 'custom' && (
          <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-800">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 font-poppins">
                  Reference Classes (Client)
                </label>
                <input
                  type="text"
                  placeholder="e.g., 1, 5, 10, 15"
                  value={localReferenceClasses}
                  onChange={handleReferenceClassesInputChange}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-lg focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black font-poppins text-sm placeholder:text-gray-500 dark:placeholder:text-gray-400"
                />
                <p className="text-xs text-gray-500 dark:text-gray-400 font-poppins">
                  Enter class numbers separated by commas. Click "Apply Class Filters" to search.
                </p>
              </div>
              
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 font-poppins">
                  Match Classes (Journal)
                </label>
                <input
                  type="text"
                  placeholder="e.g., 2, 8, 12, 20"
                  value={localMatchClasses}
                  onChange={handleMatchClassesInputChange}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-700 bg-white dark:bg-black text-black dark:text-white rounded-lg focus:outline-none focus:ring-2 focus:ring-black dark:focus:ring-white focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-black font-poppins text-sm placeholder:text-gray-500 dark:placeholder:text-gray-400"
                />
                <p className="text-xs text-gray-500 dark:text-gray-400 font-poppins">
                  Enter class numbers separated by commas. Click "Apply Class Filters" to search.
                </p>
              </div>
            </div>

            {/* Apply Button */}
            <div className="mt-4 flex justify-end">
              <button
                onClick={applyClassFilters}
                className="px-4 py-2 bg-black dark:bg-white text-white dark:text-black rounded-lg hover:bg-gray-800 dark:hover:bg-gray-200 font-poppins text-sm transition-colors"
              >
                Apply Class Filters
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Results Summary */}
      <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-800">
        <div className="flex items-center justify-between">
          <p className="text-sm font-poppins text-gray-500 dark:text-gray-400">
            Showing {totalResults} filtered result{totalResults !== 1 ? 's' : ''}
            {hasActiveFilters && ' (filtered from all results)'}
          </p>
          
          {appliedFilters && (
            <div className="text-xs text-gray-400 dark:text-gray-500">
              Server-side filtering active
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default ResultsFilters;


import React, { useState } from 'react';
import { Plus, BookOpen, Calendar, FileText, Eye, ArrowLeft } from 'lucide-react';
import { Button } from './ui/button';
import { Input } from './ui/input';

interface JournalData {
  id: string;
  journal_no: string;
  journal_date: string;
  total_device_entries: number;
  total_word_entries: number;
  status: string;
  upload_date: string;
  pdf_filename: string;
}

interface JournalListViewProps {
  journals: JournalData[];
  onSelectJournal: (journalId: string) => void;
  onAddJournal: () => void;
}

const JournalListView: React.FC<JournalListViewProps> = ({
  journals,
  onSelectJournal,
  onAddJournal
}) => {
  const [searchTerm, setSearchTerm] = useState('');

  const filteredJournals = journals.filter(journal =>
    journal.journal_no.toLowerCase().includes(searchTerm.toLowerCase()) ||
    journal.journal_date.includes(searchTerm) ||
    journal.pdf_filename.toLowerCase().includes(searchTerm.toLowerCase())
  );

  const getTotalEntries = (journal: JournalData) => {
    return (journal.total_device_entries || 0) + (journal.total_word_entries || 0);
  };

  const formatDate = (dateString: string) => {
    try {
      return new Date(dateString).toLocaleDateString();
    } catch {
      return dateString;
    }
  };

  return (
    <div className="p-6 space-y-6 bg-white dark:bg-black">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-poppins font-bold text-black dark:text-white mb-2">Journal Management</h2>
          <p className="font-poppins text-gray-600 dark:text-gray-400">
            Manage and view all journal entries ({journals.length} journals found)
          </p>
        </div>
        
        <Button
          onClick={onAddJournal}
          className="bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200 flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Add New Journal</span>
        </Button>
      </div>

      {/* Search */}
      <div className="max-w-md">
        <Input
          placeholder="Search journals by number, date, or filename..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
        />
      </div>

      {/* Journal List */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {filteredJournals.length === 0 ? (
          <div className="col-span-full text-center py-16">
            <div className="w-16 h-16 bg-gray-200 dark:bg-gray-800 rounded-full flex items-center justify-center mx-auto mb-4">
              <BookOpen className="w-8 h-8 text-gray-500 dark:text-gray-400" />
            </div>
            <h3 className="text-xl font-poppins font-semibold text-gray-600 dark:text-gray-400 mb-4">
              {journals.length === 0 ? 'No journals found' : 'No matching journals'}
            </h3>
            <p className="font-poppins text-gray-500 dark:text-gray-400 max-w-md mx-auto">
              {searchTerm ? 'Try adjusting your search terms.' : 'Add your first journal to get started.'}
            </p>
          </div>
        ) : (
          filteredJournals.map((journal) => (
            <div
              key={journal.id}
              className="bg-white dark:bg-black border border-gray-200 dark:border-gray-800 rounded-xl p-6 hover:shadow-lg dark:hover:shadow-gray-900/50 transition-all duration-300"
            >
              <div className="flex items-center justify-between mb-4">
                <div className="w-10 h-10 bg-black dark:bg-white rounded-full flex items-center justify-center">
                  <BookOpen className="w-5 h-5 text-white dark:text-black" />
                </div>
                <span className={`px-2 py-1 rounded-full text-xs font-poppins ${
                  journal.status === 'active'
                    ? 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200'
                    : 'bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200'
                }`}>
                  {journal.status}
                </span>
              </div>

              <h3 className="text-lg font-poppins font-semibold text-black dark:text-white mb-2">
                Journal No: {journal.journal_no}
              </h3>

              <div className="space-y-2 mb-4">
                <div className="flex items-center space-x-2">
                  <Calendar className="w-4 h-4 text-gray-500" />
                  <span className="text-sm font-poppins text-gray-600 dark:text-gray-400">
                    Date: {formatDate(journal.journal_date)}
                  </span>
                </div>
                <div className="flex items-center space-x-2">
                  <FileText className="w-4 h-4 text-gray-500" />
                  <span className="text-sm font-poppins text-gray-600 dark:text-gray-400">
                    {getTotalEntries(journal)} total entries
                  </span>
                </div>
                <div className="text-xs font-poppins text-gray-500 dark:text-gray-400">
                  Device: {journal.total_device_entries || 0} | Word: {journal.total_word_entries || 0}
                </div>
                <div className="text-xs font-poppins text-gray-500 dark:text-gray-400 truncate">
                  File: {journal.pdf_filename}
                </div>
                <div className="text-xs font-poppins text-gray-500 dark:text-gray-400">
                  Uploaded: {formatDate(journal.upload_date)}
                </div>
              </div>

              <Button
                onClick={() => onSelectJournal(journal.id)}
                className="w-full bg-black dark:bg-white text-white dark:text-black hover:bg-gray-800 dark:hover:bg-gray-200"
              >
                <Eye className="w-4 h-4 mr-2" />
                View Journal
              </Button>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default JournalListView;
